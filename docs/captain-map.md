# Captain map + isolated local demo

Adapted to the latest React/Flask repository. Copy only the files in this patch into the repository root; preserve your normal `.env` and database. From PowerShell with Docker Desktop running:

```powershell
python scripts/start_demo.py
```

Open http://localhost:5174/login and use the generated captain email/password printed in the terminal. My groups → Open dashboard. The script uses Docker Compose project `rollcall-demo`, its own database volume and `.env.demo` (gitignored). It creates a fresh password on each successful run, retains the existing demo group on repeat runs, and never sends real SMS. Synthetic household contacts are opted out. The original project can remain running on ports 5173/5000. Do not use this demo for real emergency coordination. To stop it without deleting demo data:

```powershell
docker compose -p rollcall-demo --env-file .env.demo -f docker-compose.demo.yml down
```

The normal project still uses `docker compose up -d --build` and normal accounts. No demo credentials are created by production startup. Authentication, CSRF, group ownership, and the latest household routes are preserved. The map uses SVG with OpenStreetMap tiles, not Leaflet (no new JS dependencies). Household markers are registered addresses, not GPS tracking. The six sample households, coordinates and replies are synthetic. Current fire points come from BCWS Fire Locations - Current: https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/502 . Distance is straight-line from the mean of mapped household coordinates, not a measure of safety or evacuation advice. Perimeters are not implemented; stored event order polygons can be drawn. No feed result is not an all-clear. The map shows fetch time and feed failure separately.

To run full tests, use the original repo's documented separate test database setup. Do not run destructive database tests on your live/demo database. Run frontend typecheck with `npm run typecheck` in frontend after `npm ci`.

## Training replay

In the captain dashboard, open **Training replay** and select **Use my location**. Allow browser location access on HTTPS or `localhost`. Enter the latitude and longitude of the evacuation spot designated for the drill, within 10 km of your location, then select **Run simulation**. Move the **Replay minute** slider to see how three fictional fires spread over six simulated hours.

The replay sends the two coordinates to FireWatch when run and does not save them or change check-in data. It does not use live fire reports or look up evacuation sites. The dashed purple line, if present, is a simulated route on a grid, not directions along open roads. Follow official evacuation instructions outside the drill.
