# Protezione Civile DPC — MCP Server

MCP server for Intric that wraps Italian Civil Protection open data as structured tools.

## Data Sources

- **Daily alert bulletins** (today/tomorrow/historical) from [opendatasicilia](https://github.com/opendatasicilia/DPC-bollettini-criticita-idrogeologica-idraulica) — processed CSV of DPC hydrogeological, hydraulic, and thunderstorm criticality bulletins covering 170 Italian alert zones
- **Seismic zone classification** from [ferdi2005/zonasismica](https://github.com/ferdi2005/zonasismica) — all ~7,900 Italian municipalities mapped to seismic zones 1–4
- **Radar products** from [radar-api.protezionecivile.it](https://radar-api.protezionecivile.it/) — latest timestamps for VMI, SRI, cumulative rainfall, hail probability, etc.

## Tools

| Tool | Description |
|------|-------------|
| `get_current_bulletin` | Today's alert levels (filter by region/zone/comune) |
| `get_tomorrow_bulletin` | Tomorrow's forecast alerts |
| `get_historical_bulletin` | Past bulletin by date (YYYY-MM-DD) |
| `get_seismic_zone` | Seismic zone classification for any Italian municipality |
| `get_latest_radar_product` | Latest radar product timestamp (VMI, SRI, CUM, etc.) |

## Run Locally

```bash
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python3 test_tools.py          # verify all tools
uvicorn server:app --port 8000 # start server
curl http://localhost:8000/health  # should return OK
```

## Deploy to Railway

```bash
railway up
```

## Connect to Intric

1. Deploy to Railway (or run locally)
2. In Intric: Settings → Integrations → MCP Servers → Add
3. URL: `https://your-domain.railway.app/sse`
4. No token needed (no-auth server)

## License

Data: CC-BY 4.0 (Protezione Civile / opendatasicilia / ferdi2005)
