# Kerala Coffee Export: Feasibility Study

Deliverable: `Kerala_Coffee_Export_Feasibility_Study.pdf`

Reproduce:

```bash
pip install comtradeapicall pandas matplotlib seaborn weasyprint pypdf
python3 scripts/fetch_comtrade.py                 # UN Comtrade (public preview API, no key)
NODE_PATH=$(npm root -g) node scripts/scrape_coffeeboard.js data/coffeeboard   # Coffee Board daily PDFs (Playwright)
python3 scripts/model.py                          # 36-month, 3-scenario financial model
python3 scripts/charts.py && python3 scripts/build_report.py
```

Source PDFs from coffeeboard.gov.in are not committed (size). Their extracted text is in `data/coffeeboard/*.txt`.
