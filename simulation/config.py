"""Default grid settings for the standalone wildfire simulator."""

# Cell width in metres. Smaller cells give finer detail but take more work to simulate.
GRID_CELL_SIZE_M = 100

# Maximum offset along either axis for one step: radius 1 gives 8 directions,
# 2 gives 16, and 3 gives 32. Larger radii allow longer centre-to-centre steps,
# such as two cells east and one north.
NEIGHBOR_RADIUS_CELLS = 1
