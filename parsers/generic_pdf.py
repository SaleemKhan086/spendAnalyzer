"""Legacy PDF table extraction (bank-specific mapping still required)."""

from __future__ import annotations

import os

import pandas as pd
import pdfplumber

PDF_FOLDER = "statements"


def extract_data_from_pdf(pdf_path: str) -> pd.DataFrame:
    all_data = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            print(f"\n--- Processing {os.path.basename(pdf_path)} ---")

            for page in pdf.pages:
                tables = page.extract_tables()

                if tables:
                    data = tables[0]

                    for row in data:
                        if len(row) >= 3:
                            try:
                                date = row[0] if len(row) > 0 else None
                                description = row[1] if len(row) > 1 else None
                                amount = row[2] if len(row) > 2 else None

                                if date and description and amount:
                                    all_data.append(
                                        {
                                            "Date": date,
                                            "Description": description,
                                            "Amount": amount,
                                        }
                                    )
                            except IndexError:
                                print(f"Skipping malformed row in {pdf_path}")
                                continue

    except Exception as exc:
        print(f"Error processing {pdf_path}: {exc}")

    return pd.DataFrame(all_data)


def process_statements(folder_path: str = PDF_FOLDER) -> pd.DataFrame:
    all_transactions = []

    if not os.path.exists(folder_path):
        print(f"Error: Folder '{folder_path}' not found.")
        return pd.DataFrame()

    for filename in os.listdir(folder_path):
        if filename.endswith(".pdf"):
            pdf_path = os.path.join(folder_path, filename)
            df = extract_data_from_pdf(pdf_path)
            if not df.empty:
                all_transactions.append(df)

    if all_transactions:
        return pd.concat(all_transactions, ignore_index=True)

    print("No data was successfully extracted.")
    return pd.DataFrame()
