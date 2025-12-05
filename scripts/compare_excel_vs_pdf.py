# scripts/compare_excel_vs_pdf.py

"""
Compare Excel vs PDF parsing results for the same fiscal years.
"""

from pathlib import Path

from tools.parsers.excel_parser import parse_official_r1_excel
from tools.parsers.pdf_parser import parse_r1_pdf


def compare_parsers():
    """Compare Excel and PDF parsing for all available fiscal years."""

    data_dir = Path("data/raw")

    # Find all R-1 files
    excel_files = sorted(data_dir.glob("dod_r1_fy*.xlsx"))
    pdf_files = sorted(data_dir.glob("dod_r1_fy*.pdf"))

    print("=" * 80)
    print("COMPARING EXCEL vs PDF PARSING")
    print("=" * 80)
    print()

    # Get fiscal years from both formats
    excel_years = {int(f.stem.split("fy")[-1]): f for f in excel_files}
    pdf_years = {int(f.stem.split("fy")[-1]): f for f in pdf_files}

    # Find fiscal years that have both formats
    both_formats = sorted(set(excel_years.keys()) & set(pdf_years.keys()))
    only_excel = sorted(set(excel_years.keys()) - set(pdf_years.keys()))
    only_pdf = sorted(set(pdf_years.keys()) - set(excel_years.keys()))

    print(f"Files found:")
    print(f"  Excel files: {len(excel_files)} - FY {sorted(excel_years.keys())}")
    print(f"  PDF files: {len(pdf_files)} - FY {sorted(pdf_years.keys())}")
    print(f"  Both formats: {len(both_formats)} - FY {both_formats}")
    if only_excel:
        print(f"  Only Excel: FY {only_excel}")
    if only_pdf:
        print(f"  Only PDF: FY {only_pdf}")
    print()

    if not both_formats:
        print("No fiscal years have both Excel and PDF formats for comparison.")
        return

    print("=" * 80)
    print("DETAILED COMPARISON")
    print("=" * 80)
    print()

    comparison_results = []

    for fy in both_formats:
        excel_file = excel_years[fy]
        pdf_file = pdf_years[fy]

        print(f"FY{fy}:")
        print(f"  Excel: {excel_file.name}")
        print(f"  PDF:   {pdf_file.name}")

        # Parse Excel
        try:
            excel_accounts = parse_official_r1_excel(str(excel_file), fy)
            excel_count = len(excel_accounts)
            excel_total = (
                sum(a["budget_authority"] for a in excel_accounts) if excel_accounts else 0
            )
            excel_success = True
        except Exception as e:
            print(f"  ❌ Excel parsing failed: {e}")
            excel_count = 0
            excel_total = 0
            excel_success = False

        # Parse PDF
        try:
            pdf_accounts = parse_r1_pdf(str(pdf_file), fy)
            pdf_count = len(pdf_accounts)
            pdf_total = sum(a["budget_authority"] for a in pdf_accounts) if pdf_accounts else 0
            pdf_success = True
        except Exception as e:
            print(f"  ❌ PDF parsing failed: {e}")
            pdf_count = 0
            pdf_total = 0
            pdf_success = False

        if not excel_success or not pdf_success:
            print()
            continue

        # Compare
        count_diff = excel_count - pdf_count
        total_diff = excel_total - pdf_total
        count_pct = (count_diff / pdf_count * 100) if pdf_count > 0 else 0
        total_pct = (total_diff / pdf_total * 100) if pdf_total > 0 else 0

        print(f"  Excel: {excel_count:4d} accounts, ${excel_total:6.1f}B")
        print(f"  PDF:   {pdf_count:4d} accounts, ${pdf_total:6.1f}B")
        print(
            f"  Diff:  {count_diff:+4d} accounts ({count_pct:+.1f}%), ${total_diff:+6.1f}B ({total_pct:+.1f}%)"
        )

        # Evaluation
        if count_diff == 0 and abs(total_diff) < 0.1:
            status = "✓ Perfect match!"
        elif abs(count_diff) <= 5 and abs(total_pct) < 1:
            status = "✓ Close match (likely minor differences in parsing)"
        elif abs(count_pct) < 5:
            status = "⚠️  Acceptable difference (< 5%)"
        else:
            status = "❌ Significant difference - investigate!"

        print(f"  {status}")
        print()

        comparison_results.append(
            {
                "fy": fy,
                "excel_count": excel_count,
                "pdf_count": pdf_count,
                "excel_total": excel_total,
                "pdf_total": pdf_total,
                "count_diff": count_diff,
                "total_diff": total_diff,
                "count_pct": count_pct,
                "total_pct": total_pct,
            }
        )

    # Summary
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)

    if comparison_results:
        exact_matches = sum(1 for r in comparison_results if r["count_diff"] == 0)
        close_matches = sum(
            1 for r in comparison_results if abs(r["count_diff"]) <= 5 and r["count_diff"] != 0
        )
        acceptable = sum(
            1 for r in comparison_results if abs(r["count_pct"]) < 5 and abs(r["count_diff"]) > 5
        )
        significant_diff = sum(1 for r in comparison_results if abs(r["count_pct"]) >= 5)

        print(f"Exact matches: {exact_matches}/{len(comparison_results)}")
        print(f"Close matches (±5 accounts): {close_matches}/{len(comparison_results)}")
        print(f"Acceptable (< 5% diff): {acceptable}/{len(comparison_results)}")
        print(f"Significant differences (≥ 5%): {significant_diff}/{len(comparison_results)}")
        print()

        # Show which parser is typically more comprehensive
        excel_higher = sum(1 for r in comparison_results if r["count_diff"] > 0)
        pdf_higher = sum(1 for r in comparison_results if r["count_diff"] < 0)

        if excel_higher > pdf_higher:
            print(
                f"📊 Excel parser found more accounts in {excel_higher}/{len(comparison_results)} cases"
            )
        elif pdf_higher > excel_higher:
            print(
                f"📊 PDF parser found more accounts in {pdf_higher}/{len(comparison_results)} cases"
            )
        else:
            print(f"📊 Parsers are balanced")

        # Recommendation
        print()
        print("RECOMMENDATION:")
        if significant_diff == 0:
            print("✓ Both parsers are working well. Use Excel when available (faster).")
        elif excel_higher > pdf_higher and significant_diff <= 1:
            print("✓ Excel parser appears more comprehensive. Prefer Excel files.")
        else:
            print("⚠️  Significant discrepancies found. Investigate specific years.")

    print("=" * 80)


if __name__ == "__main__":
    compare_parsers()
