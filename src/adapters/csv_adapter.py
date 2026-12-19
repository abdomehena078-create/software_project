"""CSV adapter that centralizes roster parsing and safe spreadsheet exports."""
import csv
import io


class CSVAdapter:
    """Translate CSV input/output to the application's normalized row format."""

    @staticmethod
    def safe_cell(value):
        if value is None:
            return ''
        if isinstance(value, str) and (
            value.lstrip().startswith(('=', '+', '-', '@'))
            or value.startswith(('\t', '\r', '\n'))
        ):
            return "'" + value
        return value

    @classmethod
    def parse_roster(cls, raw, *, max_bytes=1_000_000, max_rows=500):
        if len(raw) > max_bytes:
            raise ValueError('CSV must be at most 1 MB.')
        try:
            reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), strict=True)
            fieldnames = reader.fieldnames or []
            headers = {str(header or '').strip().lower(): header for header in fieldnames}
            if 'email' not in headers:
                raise ValueError('CSV requires an email column.')
            if len(headers) != len(fieldnames):
                raise ValueError('CSV contains duplicate headers.')
            rows = list(reader)
        except (UnicodeError, csv.Error) as exc:
            raise ValueError('Invalid UTF-8 CSV.') from exc
        if len(rows) > max_rows:
            raise ValueError(f'At most {max_rows} rows per import.')
        if not rows:
            raise ValueError('CSV contains no students.')
        return headers, rows

    @classmethod
    def encode(cls, headers, rows):
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows([cls.safe_cell(value) for value in row] for row in rows)
        return output.getvalue()
