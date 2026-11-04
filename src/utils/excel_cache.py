import os
from datetime import datetime, timedelta

import openpyxl
import pandas as pd

from src.utils.logger import logger


class ExcelCache:
    """Excel-based caching system for game deals"""

    def __init__(self, cache_file="cache_data.xlsx"):
        self.cache_file = cache_file
        self.cache_duration = timedelta(minutes=15)  # Cache expires after 15 minutes instead of 1 hour

    def _sanitize_key(self, key):
        """Sanitize key to be Excel sheet name compatible"""
        # Replace invalid characters with underscore
        invalid_chars = [":", "/", "\\", "?", "*", "[", "]"]
        for char in invalid_chars:
            key = key.replace(char, "_")
        return key

    def get_data(self, key):
        """Get data from cache if it exists and is not expired"""
        try:
            if not os.path.exists(self.cache_file):
                return None

            # Sanitize key for Excel sheet name
            sheet_name = self._sanitize_key(key)

            # Read Excel file
            df = pd.read_excel(self.cache_file, sheet_name=sheet_name)

            # Check if cache is expired
            if "timestamp" in df.columns:
                last_update = pd.to_datetime(df["timestamp"].iloc[0])
                if datetime.now() - last_update > self.cache_duration:
                    logger.info(f"Cache expired for key: {key}")
                    return None

            # Convert DataFrame to list of dictionaries
            data = df.drop(columns=["timestamp"]).to_dict("records")
            return data

        except Exception as e:
            logger.error(f"Error reading cache: {e}")
            return None

    def save_data(self, key, data):
        """Save data to cache with timestamp"""
        try:
            # Add timestamp to data
            timestamp = datetime.now()
            for item in data:
                item["timestamp"] = timestamp

            # Convert to DataFrame
            df = pd.DataFrame(data)

            # Sanitize key for Excel sheet name
            sheet_name = self._sanitize_key(key)

            # Check if file exists
            if os.path.exists(self.cache_file):
                # Check if sheet already exists
                try:
                    # Load the workbook to check if sheet exists
                    book = openpyxl.load_workbook(self.cache_file)
                    sheet_exists = sheet_name in book.sheetnames
                    book.close()

                    # If sheet exists, delete it first
                    if sheet_exists:
                        logger.info(f"Sheet {sheet_name} already exists, updating it")
                        with pd.ExcelWriter(self.cache_file, mode="a", engine="openpyxl") as writer:
                            # Access the workbook
                            workbook = writer.book
                            # If sheet exists, remove it
                            if sheet_name in workbook.sheetnames:
                                # Remove the sheet
                                workbook.remove(workbook[sheet_name])
                                # Save workbook
                                workbook.save(self.cache_file)

                    # Now we can safely write to the sheet
                    with pd.ExcelWriter(
                        self.cache_file, mode="a", engine="openpyxl", if_sheet_exists="replace"
                    ) as writer:
                        df.to_excel(writer, sheet_name=sheet_name, index=False)

                except Exception as inner_e:
                    logger.warning(f"Error handling existing sheet, creating new file: {inner_e}")
                    # If something goes wrong, recreate the file
                    df.to_excel(self.cache_file, sheet_name=sheet_name, index=False)
            else:
                # File doesn't exist, create it
                df.to_excel(self.cache_file, sheet_name=sheet_name, index=False)

            logger.info(f"💾 Cached {len(data)} deals with key '{key}'")

        except Exception as e:
            logger.error(f"Error saving to cache: {e}")

    def clear_expired(self):
        """Clear expired cache entries"""
        try:
            if not os.path.exists(self.cache_file):
                return

            # Read all sheets
            excel_file = pd.ExcelFile(self.cache_file)
            sheets = excel_file.sheet_names

            # Check each sheet
            for sheet in sheets:
                df = pd.read_excel(self.cache_file, sheet_name=sheet)
                if "timestamp" in df.columns:
                    last_update = pd.to_datetime(df["timestamp"].iloc[0])
                    if datetime.now() - last_update > self.cache_duration:
                        # Remove expired sheet
                        with pd.ExcelWriter(self.cache_file, mode="a", engine="openpyxl") as writer:
                            writer.book.remove(writer.book[sheet])
                        logger.info(f"Cleared expired cache for key: {sheet}")

        except Exception as e:
            logger.error(f"Error clearing expired cache: {e}")

    def clear_all(self):
        """Clear all cache entries"""
        try:
            if os.path.exists(self.cache_file):
                os.remove(self.cache_file)
                logger.info("All cache cleared")
        except Exception as e:
            logger.error(f"Error clearing all cache: {e}")
