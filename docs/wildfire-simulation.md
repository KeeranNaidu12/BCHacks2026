# Wildfire simulation

[Documentation index](README.md) · [Project README](../README.md)

The simulator shows how a fire **might** spread over time under assumed speeds. It draws all ignition sites on one map and shows the total area reached at the selected minute. If simulated footprints overlap, their shared ground is counted only once.

The [dataset](../dataset/) contains original KMZ files and CSV exports. The Fire Points provide recorded locations and ignition times. A Fire Perimeter is a mapped outline, not a series of measured boundaries over time. The outline can be compared with the simulation, but it cannot confirm the simulated arrival time.

## Run the demo

Use Python 3.12 with Matplotlib and a graphical desktop. Matplotlib is already used by this standalone demo but is not part of the Flask app's [requirements](../requirements.txt). No database or SMS credentials are needed.

Run from the repository root:

```powershell
python -m simulation.plot_wildfire
```

For a repeatable six-fire demo in a compact area:

```powershell
python -m simulation.plot_wildfire --count 6 --seed 42 --bbox -121.456 52.912 -121.376 52.95
```

| Option | What it does |
| --- | --- |
| `--count N` | Selects the number of simulated ignition sites. Defaults to one; `N` must be a positive integer. |
| `--point LONGITUDE LATITUDE` | Specifies an ignition location. Repeat for multiple sites. Missing locations are drawn from the dataset inside the bounding box. |
| `--target LONGITUDE LATITUDE` | Sets the location for the simulated arrival estimate. |
| `--speed-m-per-hour SPEED` | Uses the same assumed spread speed at every site. |
| `--speed-range MIN MAX` | Draws each speed independently and uniformly from the chosen range in m/h. |
| `--random` | Draws the number of new starts from the fitted negative binomial model. This controls the ignition count, not spread speed. |

For a replay using two recorded ignitions and their times:

```powershell
python -m simulation.plot_wildfire --year 2024 --fire-number C11482 --fire-number C11484
```

The replay uses recorded points and times, but the spread is still simulated. Use the **Minute** slider or **Play/Pause** to move through time. Use **+**, **−**, or click an ignition site to zoom. The notes show which fire is expected to reach the target first.

## Use it in Python

Import `WildfireSimulation` from [`simulation`](../simulation/). Pass `fire_points` as `(longitude, latitude)` pairs, `timestamp` as the simulation start, and `current_position` as the target coordinate. `.run()` returns the spread frames and arrival estimates. `result.estimated_arrivals` follows the input order and uses `None` when the target is not reached within the simulation. `result.estimated_arrival` gives the earliest arrival.

These times are for the demo, not an evacuation forecast.

## Check the simulator

```powershell
python -m unittest discover -s simulation -v
```

If a teammate can't open the plot, record the operating system, repo commit, `python --version`, `python -m pip show matplotlib`, the command they ran, and the full error. A missing Matplotlib package and an unavailable graphical backend are different problems.
