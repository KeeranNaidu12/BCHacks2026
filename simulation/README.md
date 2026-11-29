# Simulation inputs and results

See the [simulation guide](../docs/wildfire-simulation.md) for setup and basic commands. The simulator is separate from the FireWatch app and reads the wildfire CSVs without modifying them.

## Grid settings

Edit [`config.py`](config.py) and restart the simulator to change its defaults:

| Setting | Default | Effect |
| --- | ---: | --- |
| `GRID_CELL_SIZE_M` | 100 | Width of a grid cell in metres. Smaller cells give finer detail and take more work to simulate. |
| `NEIGHBOR_RADIUS_CELLS` | 1 | Maximum grid offset along either axis for a single spread step. Radius 1 gives 8 directions, radius 2 gives 16, and radius 3 gives 32. |

Eight is the limit for *immediately adjacent* squares. A larger radius adds headings such as two cells east and one north; it does not add a second heading for an existing direction. These longer steps link cell centres, not a continuous fire front between cells. Distance and wind adjustment are applied to each allowed step, and target arrival uses the same steps as the map. Larger radii take more work to simulate.

In Python, override these defaults with `cell_size_m` and `neighbor_radius_cells` on `WildfireSimulation`.

## Steady wind

Run from the repository root:

```powershell
python -m simulation.plot_wildfire --seed 42 --speed-m-per-hour 150 --wind-toward 90 --wind-speed-kmh 20
```

- `--wind-toward` is the bearing the wind blows **toward**: 0° north, 90° east, 180° south, 270° west.
- `--wind-speed-kmh` sets the steady wind in km/h. Zero gives calm spread. To set the effect directly, use `--wind-factors DOWNWIND UPWIND` instead of a wind speed.
- The base fire spread speed is in m/h. Given wind speed `w` in km/h, the demo uses `e = w / (w + 20)`, with downwind and upwind factors `1 + 2e` and `1 - 2e/3`. Cosine interpolation sets the factors for directions in between.

The spread map and arrival estimate use the same directional travel costs. This rule is not calibrated to observed fire growth and is not an evacuation forecast.

## Python results

Import `WildfireSimulation` and `WindEffect` from `simulation`. To add wind to a simulation, pass `wind=WindEffect.from_speed(toward_degrees=90, speed_kmh=20)`.

`WildfireSimulation.run()` returns:

| Result | Meaning |
| --- | --- |
| `frames` | Elapsed hours and reached grid cells at each frame. |
| `total_burned_area_ha` | Total simulated burned area in hectares at the end of the run. |
| `burned_area_ha_by_hour` | Cumulative burned area in hectares at each elapsed hour in `frames`. |
| `estimated_arrival` | Earliest simulated arrival at the target, or `None`. |
| `estimated_arrivals` | One estimate per ignition, in input order. `None` means not reached within the run. |

Area results count each grid cell once even when multiple fires reach it.

## MCTS entities

Import `MCTSNode` and `EvacuationSimulation` from `simulation.entities`. The subclass takes the same inputs as `WildfireSimulation` plus `safe_zone=(longitude, latitude)` for one destination or `safe_zones=[(longitude, latitude), ...]` for several. `initial_node()` maps the traveller's current position to the fire grid. `node_at(cell)` makes a node after a move, and `is_goal(cell)` checks all destinations. A destination node has no further moves.

Each node stores its grid cell and up to eight immediately adjacent moves, even if the fire uses more spread directions. A caller can supply a subset through `allowed_moves` to `node_at()`. These are candidate moves for a training exercise, not checked evacuation paths. The inherited `run()` still reports fire arrival at `current_position` without running the route search.

## MCTS training demo

Supply `--safe-zone` to enable route planning. In this mode `--target` is the traveller's starting position. Coordinates are longitude, latitude.

```powershell
python -m simulation.plot_wildfire --count 3 --seed 42 --point -121.445 52.926 --point -121.42 52.937 --point -121.397 52.938 --target -121.443 52.923 --safe-zone -121.423 52.915 --departure-minute 18 --travel-speed-kmh 4 --wind-toward 60 --wind-speed-kmh 25
```

The map animates the traveller along the selected route. The fire animation continues after arrival. Each rollout's score is the smallest simulated time buffer along the full route. The exploitation term is the average score for that move; an exploration term gives less-tested moves a chance. Among the routes found, the planner prefers the biggest buffer, then shorter travel time. It returns no route if none of its rollouts passes the modeled checks.

For multiple destinations, set `--evacuation-count N` and repeat `--safe-zone LONGITUDE LATITUDE` for as many coordinates as you have. Missing locations are sampled from distinct grid cells 4–12 steps from the start. Add `--prompt-destinations` to enter missing coordinates at the terminal, or press Enter to randomize that slot. Add `--seed` to repeat a scenario. The map labels the candidates `D1`, `D2`, and so on, and the notes identify which one the planner chose.

Add `--wait-minutes 10` to test an assumed 10-minute wait **after arriving**. The planner checks both the route and the wait, and the smallest buffer includes both. If the wait runs past the simulation horizon, the result is unknown rather than a pass. Without this option, only the route is checked. Responder access and rescue time are not modeled.

Add `--probability-trials 200 --seed 42` to compare destinations across randomized training conditions. The map shows one reference run. The simulator finds one route per destination in that reference (trying without the wait if necessary), then holds all routes and departure times fixed across trials. Each trial keeps the ignition sites and times fixed, draws one wind shared by all fires (uniform direction, uniform speed from 0 to 40 km/h), and redraws base fire speeds if a speed range is in use. An explicitly fixed base speed stays fixed.

For a larger comparison, use `--probability-trials 1000 --probability-workers 4 --seed 42`. The workers evaluate independent fire trials on separate CPU processes; a fixed seed gives the same results with one or several workers. Small comparisons can be faster with one worker because starting processes costs time. Set `--mcts-iterations 600` separately to let each route search explore more moves (default: 300). That number controls the search, not the wind sample or the percentage denominator.

The terminal shows two rates for each scored destination: the fraction of trials where **no fire arrived at the destination by the end of the wait** (or traveller arrival if no wait was supplied), and the fraction where **the entire route also cleared the modeled fire**. The map labels show the second rate. The planner picks the fixed route with the highest full-route clearance rate, breaking ties by shorter travel time. It shows no choice when no tested route clears any trial. A destination without a reference route, or whose wait cannot be evaluated within the run, is not scored. The rates depend on the training assumptions; they do not measure real-world safety or responder access.

Set the first departure with `--departure-minute`. After the traveller reaches a destination, the replay automatically starts a new leg **from that destination** if fire approaches it in the reference run. It considers only configured destinations that have not been abandoned. When probability trials are enabled, it ranks the alternate routes by full-route clearance, keeping only routes that also pass the reference route and wait checks. These rates describe the new leg, not the whole trip. If no alternative passes, the marker stays where it is and the replay shows **No modeled exit found**. Moving the slider shows the corresponding leg; it does not change the departure plan.

Use `--travel-speed-kmh 40 --packing-minutes 15` to test travel at an assumed car speed with a requested 15-minute preparation window. When packing is enabled, `--departure-minute` is the start of that window. The planner first checks leaving immediately, then checks a delay capped by the reference route's smallest time buffer minus the warning margin. It keeps the delay only if the delayed route retains that margin and, when trials are enabled, its full-route clearance count does not drop under the same sampled conditions. Otherwise it keeps the immediate departure. It does not search every possible packing duration. The map reports the requested and modeled packing time, the distance along the chosen grid route, and the travel time. It does not find the shortest road route or estimate a safe time to wait in a real incident.

In Run notes, **Fire ETA at traveller** follows the current grid cell. The warning and relocation use a window of one slider minute plus the minimum modeled time to leave a cell. That is a training rule, not a safe-to-wait timer. The replay does not replan mid-move or send any message.

`result.first_arrival_hours` provides the earliest modeled arrival for each reached cell. In Python, `simulation.mcts.plan_route(evacuation, result)` returns a `RoutePlan` or `None`. Unreached cells only provide a lower bound through the simulation horizon, not an all-clear. The planner uses grid moves, not a verified road network, and does not give real evacuation directions.

## Use `EvacuationPlanner` from Python

The planner takes a wildfire scenario and a list of `(longitude, latitude)` training destinations. It does not open a plot, print, send alerts, or depend on the FireWatch app.

```python
from datetime import datetime

from simulation import EvacuationPlanner, WildfireSimulation

wildfire = WildfireSimulation(
    fire_points=[(-121.42, 52.93)],
    timestamp=datetime(2026, 7, 18, 16),
    current_position=(-121.41255, 52.9246),
)
destinations = [(-121.40808, 52.9336), (-121.42, 52.9516)]
planner = EvacuationPlanner(
    wildfire, destinations, wait_minutes=30, probability_trials=200, seed=42,
)
legs = planner.plan(departure_minute=20)

for leg in legs:
    if leg.destination_index is None:
        print(leg.minute, "No modeled exit found")
        continue
    target = planner.destinations[leg.destination_index]
    score = leg.scores[leg.destination_index] if leg.scores is not None else None
    print(leg.minute, target, leg.route.travel_minutes)
    if score is not None:
        print(f"Modeled route clearance: {score.route_passes}/{score.trials}")
```

`plan()` returns the first decision and any automatic relocations in time order. `minute` is measured from the scenario timestamp. `origin` and `route.cells` are grid cells; `route.arrival_hours` uses the same scenario clock in hours. `destination_index` and `previous_destination_index` are zero-based indices into the original destination list. With trials enabled, `scores` has one slot per input destination (`None` means not scored). If no modeled exit was found, `route` and `destination_index` are `None`.

Use `planner.plan(departure_minute=20, packing_minutes=15)` to request an initial preparation window. The first leg reports `requested_packing_minutes`, actual `packing_minutes`, and the resulting departure `minute`. Each successful leg reports `distance_km` measured along its grid route. `leg.selected_score` gives the chosen destination's trial score, when available.

Use `planner.plan(..., spread=wildfire.run())` if you already have a reference result from the same scenario. If a script uses `probability_workers > 1`, call the planner inside an `if __name__ == "__main__":` guard so worker startup works on Windows.
