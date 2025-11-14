import argparse
import os
import uuid
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
import tldextract

from models import CuratedResource, Subject
from normalize import normalize_url, compute_fingerprint
from validate import validate_url
from engines import gpt_adapter, claude_adapter, perplexity_adapter, gemini_adapter, gpt_final_eval
from sheets import SheetsWriter
from store import Store
from auditor import audit_resources


load_dotenv()


def parse_subject_from_url(url: str) -> Subject:
    url = url.rstrip("/")
    slug = url.split("/")[-1]
    name = slug.replace("-", " ").title()
    return Subject(slug=slug, name=name, url=url)


def process_subject(
    subject: Subject,
    store: Store,
    sheets_writer: SheetsWriter,
    max_per_engine: int,
    min_trust: int,
    timeout: int
):
    print(f"\n{'=' * 60}")
    print(f"Processing: {subject.name} ({subject.slug})")
    print(f"{'=' * 60}")

    store.upsert_subject(subject.slug, subject.name, str(subject.url))

    all_resources = []

    seed_fingerprint = compute_fingerprint(str(subject.url))
    if not store.has_fingerprint(subject.slug, seed_fingerprint):
        store.add_fingerprint(subject.slug, seed_fingerprint, str(subject.url))

        seed_domain = tldextract.extract(str(subject.url)).registered_domain
        seed_resource = CuratedResource(
            title=subject.name,
            url=subject.url,
            domain=seed_domain,
            source_type="reference",
            trust_score=80,
            access="open",
            license="unknown",
            ingestible="yes",
            format="html",
            why_included="Subject seed URL",
            found_by="seed",
            dedupe_fingerprint=seed_fingerprint,
            status="ok",
            final_approved="pending",
            first_seen_at=datetime.utcnow(),
            last_checked_at=datetime.utcnow()
        )
        print(f"[SEED] Added seed resource")
        all_resources.append(seed_resource)

    skip_urls = store.get_subject_urls(subject.slug)
    print(f"Skip list size: {len(skip_urls)}")

    engines = [
        ("GPT", gpt_adapter),
        ("Claude", claude_adapter),
        ("Perplexity", perplexity_adapter),
        ("Gemini", gemini_adapter)
    ]

    for engine_name, engine_func in engines:
        print(f"\n[{engine_name}] Running...")

        try:
            items = engine_func(
                subject.name,
                subject.slug,
                str(subject.url),
                skip_urls,
                max_per_engine
            )

            print(f"[{engine_name}] Returned {len(items)} items")

            engine_resources = []
            for item in items:
                url_str = item.get("url", "")
                if not url_str or url_str in skip_urls:
                    continue

                normalized = normalize_url(url_str)
                fingerprint = compute_fingerprint(url_str)

                if store.has_fingerprint(subject.slug, fingerprint):
                    continue

                status, info = validate_url(url_str, timeout)
                domain = tldextract.extract(url_str).registered_domain

                resource = CuratedResource(
                    title=item.get("title", "Unknown"),
                    url=url_str,
                    domain=domain,
                    source_type=item.get("source_type", "reference"),
                    trust_score=70,
                    access="open",
                    license="unknown",
                    ingestible="yes",
                    format="html",
                    why_included=item.get("why_included", "Curated resource"),
                    found_by=item.get("found_by", engine_name.lower()),
                    dedupe_fingerprint=fingerprint,
                    status=status,
                    first_seen_at=datetime.utcnow(),
                    last_checked_at=datetime.utcnow()
                )

                engine_resources.append(resource)
                store.add_fingerprint(subject.slug, fingerprint, url_str)
                skip_urls.append(url_str)

            audited = audit_resources(engine_resources, min_trust)
            all_resources.extend(audited)

            print(f"[{engine_name}] Kept {len(audited)} after audit")

        except Exception as e:
            print(f"[{engine_name}] Error: {e}")
            store.log(subject.slug, "error", f"{engine_name} failed: {e}")

    if all_resources:
        try:
            decisions = gpt_final_eval(subject.name, all_resources)
            approved_count = 0
            for resource in all_resources:
                url_str = str(resource.url)
                if decisions.get(url_str, True):
                    resource.final_approved = "approved"
                    approved_count += 1
                else:
                    resource.final_approved = "rejected"
            print(f"\n[FINAL] Approved {approved_count} of {len(all_resources)} resources")
        except Exception as e:
            print(f"\n[FINAL] Evaluation error: {e}")
            store.log(subject.slug, "error", f"Final eval failed: {e}")

    if all_resources:
        sheets_writer.write_resources(subject.slug, all_resources)

    print(f"\nTotal resources added: {len(all_resources)}")
    store.log(subject.slug, "info", f"Completed with {len(all_resources)} resources")


def main():
    parser = argparse.ArgumentParser(description="Curate Goodrich Room resources")
    parser.add_argument("--urls-file", required=True, help="Path to newline-separated URLs file")
    parser.add_argument("--sheet", required=True, help="Google Sheet title")
    parser.add_argument("--only-first", action="store_true", help="Process only the first URL")
    parser.add_argument("--max-per-engine", type=int, default=40, help="Max items per engine")
    parser.add_argument("--min-trust", type=int, default=80, help="Minimum trust score")
    parser.add_argument("--timeout", type=int, default=12, help="HTTP timeout in seconds")

    args = parser.parse_args()

    urls_path = Path(args.urls_file)
    if not urls_path.exists():
        print(f"Error: {args.urls_file} not found")
        return

    with open(urls_path, "r") as f:
        urls = [line.strip() for line in f if line.strip()]

    if args.only_first:
        urls = urls[:1]

    print(f"Processing {len(urls)} subject(s)")

    run_id = str(uuid.uuid4())
    store = Store()
    store.start_run(run_id, args.only_first)

    sheets_writer = SheetsWriter(args.sheet)

    try:
        for url in urls:
            subject = parse_subject_from_url(url)
            process_subject(
                subject,
                store,
                sheets_writer,
                args.max_per_engine,
                args.min_trust,
                args.timeout
            )

        store.finish_run(run_id)
        print(f"\nRun complete: {run_id}")

    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        store.log("system", "warning", f"Run {run_id} interrupted")
    except Exception as e:
        print(f"\nFatal error: {e}")
        store.log("system", "error", f"Run {run_id} failed: {e}")
        raise


if __name__ == "__main__":
    main()
