import os
import time
from datetime import datetime
from google.oauth2.service_account import Credentials
from google.auth import default
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from models import CuratedResource


SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

COLUMN_ORDER = [
    "title", "url", "domain", "source_type", "trust_score", "access",
    "license", "ingestible", "format", "why_included", "found_by",
    "dedupe_fingerprint", "status", "first_seen_at", "last_checked_at",
    "final_approved"
]


class SheetsWriter:
    def __init__(self, sheet_title: str):
        creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

        if creds_path and os.path.exists(creds_path):
            self.creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
            print("Using service account credentials")
        else:
            self.creds, project = default(scopes=SCOPES)
            print("Using Application Default Credentials (gcloud auth)")

        self.service = build("sheets", "v4", credentials=self.creds)
        self.sheet_title = sheet_title
        self.spreadsheet_id = None

    def _get_or_create_spreadsheet(self):
        if self.spreadsheet_id:
            return self.spreadsheet_id

        try:
            response = self.service.spreadsheets().create(body={
                "properties": {"title": self.sheet_title}
            }).execute()
            self.spreadsheet_id = response["spreadsheetId"]
            print(f"Created spreadsheet: {self.spreadsheet_id}")
            return self.spreadsheet_id

        except HttpError as e:
            print(f"Error creating spreadsheet: {e}")
            raise

    def _ensure_tab(self, subject_slug: str):
        spreadsheet_id = self._get_or_create_spreadsheet()

        try:
            sheet_metadata = self.service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
            sheets = sheet_metadata.get("sheets", [])

            existing_tabs = [s["properties"]["title"] for s in sheets]

            if subject_slug not in existing_tabs:
                self.service.spreadsheets().batchUpdate(
                    spreadsheetId=spreadsheet_id,
                    body={
                        "requests": [
                            {
                                "addSheet": {
                                    "properties": {"title": subject_slug}
                                }
                            }
                        ]
                    }
                ).execute()
                print(f"Created tab: {subject_slug}")

                header_row = [[col for col in COLUMN_ORDER]]
                self.service.spreadsheets().values().update(
                    spreadsheetId=spreadsheet_id,
                    range=f"{subject_slug}!A1:P1",
                    valueInputOption="RAW",
                    body={"values": header_row}
                ).execute()

        except HttpError as e:
            print(f"Error ensuring tab: {e}")
            raise

    def write_resources(self, subject_slug: str, resources: list[CuratedResource]):
        if not resources:
            return

        self._ensure_tab(subject_slug)
        spreadsheet_id = self._get_or_create_spreadsheet()

        rows = []
        for resource in resources:
            row = [
                resource.title,
                str(resource.url),
                resource.domain,
                resource.source_type,
                resource.trust_score,
                resource.access,
                resource.license,
                resource.ingestible,
                resource.format,
                resource.why_included,
                resource.found_by,
                resource.dedupe_fingerprint,
                resource.status,
                resource.first_seen_at.isoformat(),
                resource.last_checked_at.isoformat(),
                resource.final_approved
            ]
            rows.append(row)

        try:
            self.service.spreadsheets().values().append(
                spreadsheetId=spreadsheet_id,
                range=f"{subject_slug}!A:P",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": rows}
            ).execute()
            print(f"Wrote {len(rows)} rows to {subject_slug}")

        except HttpError as e:
            if e.resp.status == 429:
                print("Rate limited, waiting 10 seconds...")
                time.sleep(10)
                self.write_resources(subject_slug, resources)
            else:
                print(f"Error writing to sheet: {e}")
                raise
