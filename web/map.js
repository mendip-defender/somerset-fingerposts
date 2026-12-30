(() => {
const $ = i => document.getElementById(i), box = $('map'), D = window.FINGERPOSTS;
const colour = {good:'#fff', fair:'#f2c230', poor:'#d9541e', damaged:'#15181a', unknown:'#9aa4a8'};
const items = [...document.querySelectorAll('.posts li')];
let map, group, first = true;
if (box && window.L) {
  map = L.map(box, {scrollWheelZoom: false});
  // Village names show until the OpenStreetMap tiles arrive, so the map still reads if they are blocked.
  const names = L.layerGroup().addTo(map), far = () => box.classList.toggle('far', map.getZoom() < 11);
  map.on('zoomend', far);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, referrerPolicy: 'strict-origin-when-cross-origin',
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).on('tileload', () => names.remove()).addTo(map);
  group = L.layerGroup().addTo(map);
  const b = L.latLngBounds(D.posts.map(p => [p.lat, p.lon]));
  if (D.places) { // one post: draw a line to each place on its arms
    const o = [D.posts[0].lat, D.posts[0].lon];
    D.places.forEach(p => {
      L.polyline([o, [p.lat, p.lon]], {color: '#15181a', weight: 2.5, dashArray: '7 6'}).addTo(map);
      if (L.latLng(o).distanceTo([p.lat, p.lon]) < 9000) b.extend([p.lat, p.lon]);
    });
    b.extend(L.latLng(o).toBounds(D.posts[0].radius * 2.4));
  }
  map.fitBounds(b.pad(.08));
  (D.names || D.places || []).forEach(p => L.circleMarker([p.lat, p.lon], {radius: 3, color: '#15181a', weight: 1, fillOpacity: 1, interactive: false})
    .bindTooltip(p.name, {permanent: true, direction: 'right', className: 'v', offset: [4, 0]}).addTo(names));
  far();
}
const draw = posts => {
  if (!map) return;
  group.clearLayers();
  posts.forEach(p => {
    const o = [p.lat, p.lon];
    L.circle(o, {radius: p.radius, color: '#a83c14', weight: 1.5, fillOpacity: .14, interactive: false}).addTo(group);
    const m = L.marker(o, {title: p.name, alt: p.name, icon: L.divIcon({className: 'pin', iconSize: [30, 42], iconAnchor: [15, 42], popupAnchor: [0, -38],
      html: `<svg width="30" height="42" viewBox="0 0 34 46"><path d="M15 6h4v40h-4zM12 6l5-6 5 6z" fill="#15181a"/><path d="M1 9h26l6 5.5-6 5.5H1z" fill="${colour[p.grade]}" stroke="#15181a" stroke-width="2"/></svg>`})}).addTo(group);
    if (p.url) {
      const a = document.createElement('a'), d = document.createElement('div');
      a.href = p.url; a.textContent = p.name;
      d.append(a, document.createElement('br'), 'Condition: ' + p.grade);
      if (p.status) d.append(document.createElement('br'), p.status);
      m.bindPopup(d);
    }
  });
};
const show = () => {
  const q = $('q').value.trim().toLowerCase(), c = $('c').value, l = $('l').value, k = $('p').value, d = $('d').value, h = $('h').value;
  const on = new Set();
  items.forEach(li => {
    const homes = li.dataset.homes; // each parish the post is in or next to, as district/parish
    const ok = (!c || li.dataset.grade === c) && (!l || li.dataset.sure === l) && li.dataset.codes.includes(k) && (!d || (d === 'none' ? !homes : homes.split('|').some(x => x.startsWith(d + '/')))) && (!h || homes.split('|').includes(h)) && li.dataset.text.includes(q);
    li.hidden = !ok;
    if (ok) on.add(li.id);
  });
  $('n').textContent = on.size ? `Showing ${on.size} of ${items.length} posts.` : 'No posts match. Clear the search or choose another filter.';
  const v = D.posts.filter(p => on.has(p.id));
  draw(v);
  if (map && !first && v.length) map.fitBounds(L.latLngBounds(v.map(p => [p.lat, p.lon])).pad(.2), {maxZoom: 13, animate: false});
  first = false;
};
if ($('f')) {
  $('f').hidden = false;
  // Choosing a district leaves only its own parishes to pick from.
  const groups = [...$('h').querySelectorAll('optgroup')];
  $('d').addEventListener('input', () => {
    const was = $('h').value, d = $('d').value;
    groups.forEach(g => g.remove());
    $('h').append(...groups.filter(g => !d || g.label === d));
    $('h').value = was;
    if ($('h').selectedIndex < 0) $('h').value = '';
    $('h').disabled = d === 'none';
  });
  $('f').addEventListener('submit', e => e.preventDefault());
  ['q', 'd', 'h', 'c', 'p', 'l'].forEach(i => $(i).addEventListener('input', show));
  show();
} else draw(D.posts);
})();
