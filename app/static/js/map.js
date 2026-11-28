// Preview only: no household coordinates or evacuation order supplied.
document.addEventListener('DOMContentLoaded', () => {
  const element = document.getElementById('map');
  if (!element || !window.L) return;
  // No external tiles requested; no fabricated markers or emergency boundaries.
  element.textContent = '';
  const map = L.map(element, { attributionControl: true }).setView([49.86, -119.58], 12);
  map.attributionControl.addAttribution('Preview only — no basemap or live data');
});
