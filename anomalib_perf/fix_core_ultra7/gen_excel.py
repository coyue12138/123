import sys

import pandas as pd
from openpyxl.utils import get_column_letter


def main():
    src, dst = sys.argv[1], sys.argv[2]
    idx = sys.argv[3] if len(sys.argv) > 3 else None

    sheets = {'summary': pd.read_csv(src, encoding='utf-8-sig')}
    if idx:
        try:
            sheets['runs_index'] = pd.read_csv(idx, encoding='utf-8-sig')
        except Exception:
            pass

    with pd.ExcelWriter(dst, engine='openpyxl') as w:
        for name, d in sheets.items():
            d.to_excel(w, index=False, sheet_name=name)
            ws = w.book[name]
            for j, col in enumerate(d.columns, 1):
                vals = [str(v) for v in d[col].tolist()]
                width = max([len(str(col))] + [len(v) for v in vals]) + 2 if vals else len(str(col)) + 2
                ws.column_dimensions[get_column_letter(j)].width = min(width, 40)
    print('EXCEL_OK', dst)


if __name__ == '__main__':
    main()
