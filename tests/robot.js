/* Pruebas automáticas. Se cargan en la consola con el juego abierto:
     Robot.revisar()              comprueba mapas, textos y rutas de los 20 capítulos
     Robot.jugar(capítulo, nivel) juega un capítulo completo (ambos desde 0)
     Robot.quieto(capítulo)       comprueba que sin jugar no se avanza */
window.Robot = (() => {
  const KEYS = ['ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight'];
  const hold = d => { input.held = d === null ? [] : [KEYS[d]]; };
  const tap = a => input.pressed.add(a);

  function revisar() {
    const errors = [], bad = m => errors.push(m);
    const strings = (o, out = []) => { if (typeof o === 'string') out.push(o); else if (o && typeof o === 'object') Object.values(o).forEach(v => strings(v, out)); return out; };
    const keepFrame = { ...save };
    STORY.forEach((c, ci) => {
      const at = `cap ${ci + 1}`;
      if (c.name.length > 18) bad(`${at}: nombre largo`);
      if (c.title.length > 32) bad(`${at}: título largo`);
      const [kind, look] = c.icon.split(':');
      if (!(kind === 'spr' ? SPR : kind === 'horse' ? HORSE : TILE)[look]) bad(`${at}: icono ${c.icon}`);
      for (const s of strings([c.steps, c.outro, c.scenes.map(x => x.npcs), c.memo, c.title])) {
        for (const ch of s.normalize('NFC')) if (!/[\x20-\x7eáéíóúüñÁÉÍÓÚÑ¡¿]/.test(ch)) bad(`${at}: letra "${ch}" sin dibujo en "${s.slice(0, 30)}"`);
        for (const w of s.split(' ')) if (w.length > 36) bad(`${at}: palabra larga`);
      }
      const speakers = new Set();
      for (const s of strings([c.steps, c.outro, c.scenes.map(x => x.npcs)])) { const m = s.match(/^([A-ZÁÉÍÓÚÑ][\p{L} ]{1,18}): /u); if (m) speakers.add(m[1]); }
      for (const w of speakers) if (!WHO[w] || !SPR[WHO[w]]) bad(`${at}: sin retrato ${w}`);
      c.steps.forEach((t, k) => {
        if (!TASKS[t.type]) bad(`${at}.${k}: tarea ${t.type}`);
        if ((t.text || '').length > 38) bad(`${at}.${k}: aviso largo`);
        loadStep(ci, k); game.dialog = null; game.state = 'PLAYING';
        if (k > 2) game.map = game.map.map(r => r.map(x => x === 'G' ? 'd' : x));
        const p = game.player, w = game.map[0].length;
        if (game.map.some(r => r.length !== w)) bad(`${at}.${k}: mapa irregular`);
        if (w < 15 || game.map.length < 9) bad(`${at}.${k}: mapa chico`);
        if (solidAt(p.x + 8, p.y + 8)) bad(`${at}.${k}: inicio en muro`);
        const reach = (x, y, near) => {
          const seen = new Set(), q = [cell(p)]; seen.add(q[0] + '');
          while (q.length) {
            const [cx, cy] = q.shift();
            if (near ? Math.abs(cx - x) + Math.abs(cy - y) === 1 : cx === x && cy === y) return true;
            for (let d = 0; d < 4; d++) { const nx = cx + DX[d], ny = cy + DY[d]; if (seen.has(nx + ',' + ny) || solidAt(nx * 16 + 8, ny * 16 + 8) || game.npcs.some(n => !n.flat && cell(n) + '' === nx + ',' + ny && !(nx === x && ny === y))) continue; seen.add(nx + ',' + ny); q.push([nx, ny]); }
          }
          return false;
        };
        for (const n of game.npcs) {
          const [x, y] = cell(n);
          if (!SPR[n.look] && !['horse', 'none'].includes(n.look) && !TILE[n.look]) bad(`${at}.${k}: aspecto ${n.look}`);
          if (solidAt(n.x + 8, n.y + 8)) bad(`${at}.${k}: ${n.id} en muro`);
          if (!reach(x, y, !n.flat)) bad(`${at}.${k}: ${n.id} inalcanzable`);
        }
        if (t.type === 'talk') for (const id of Object.keys(t.say)) if (!game.npcs.some(n => n.id === id)) bad(`${at}.${k}: falta ${id}`);
        for (const [x, y] of [...(t.items || []), ...(t.at ? [t.at] : []), ...(k === 0 || 'scene' in t ? c.scenes[game.scene].loot || [] : [])]) if (t.type !== 'x' && !reach(x, y, false) && !(game.map.some(r => r.includes('G')))) bad(`${at}.${k}: punto ${x},${y} inalcanzable`);
        for (const g of game.actors) if (g.ai === 'patrol') for (const e of g.range) { const x = DX[g.dir] ? e : g.x, y = DX[g.dir] ? g.y : e; for (let v = g.range[0]; v <= g.range[1]; v += 16) if (solidAt((DX[g.dir] ? v : x) + 8, (DX[g.dir] ? y : v) + 8)) bad(`${at}.${k}: ronda choca en ${v / 16}`); }
        for (const [kindF, x, y] of (t.list || []).flat()) if (kindF !== 'canon' && kindF !== 'dummy') { const [fx, fy] = freeCell(x, y); if (!reach(fx, fy, false)) bad(`${at}.${k}: enemigo ${x},${y} aislado`); }
      });
    });
    Object.assign(save, keepFrame);
    return [...new Set(errors)];
  }

  function walk(target) {
    const p = game.player, dx = target.x - p.x, dy = target.y - p.y;
    let gx = dx, gy = dy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) > 14) {
      const n = nextCell(p, target);
      if (n) { gx = n[0] * T - p.x; gy = n[1] * T - p.y; const [cx] = cell(p), side = n[0] !== cx, off = side ? gy : gx; if (Math.abs(off) > 2) { hold(side ? (gy > 0 ? DOWN : UP) : (gx > 0 ? RIGHT : LEFT)); return; } }
    }
    if (Math.abs(gx) < 1.5 && Math.abs(gy) < 1.5) { hold(null); return; }
    hold(Math.abs(gx) > Math.abs(gy) ? (gx > 0 ? RIGHT : LEFT) : (gy > 0 ? DOWN : UP));
  }
  function talkTo(n) {
    const p = game.player;
    if (interactTarget() === n) { hold(null); if (game.frame % 3 === 0) tap('ok'); return; }
    if (dist(p, n) < 24 && !n.flat && Math.min(Math.abs(p.x - n.x), Math.abs(p.y - n.y)) < 6) hold(dirTo(p, n)); else walk(n);
  }
  /* Busca una ruta en el espacio y el tiempo que no cruce la vista de los guardias */
  function sneak(target, guards) {
    const S = 14, N = 90, sim = guards.map(g => Object.assign(Object.create(Enemy.prototype), g)), danger = [];
    const p = game.player, [sx, sy] = cell(p), [tx, ty] = cell(target);
    for (let t = 0; t < N; t++) {
      const seen = new Set();
      for (let f = 0; f < S; f++) {
        for (const g of sim) {
          const sign = DX[g.dir] + DY[g.dir], axis = DX[g.dir] ? 'x' : 'y';
          if (g.pause > 0) { if (--g.pause === 0) g.dir = OPP[g.dir]; } else { g[axis] += sign * 0.5; if (g[axis] === g.range[sign > 0 ? 1 : 0]) g.pause = 40; }
          if (f % 4) continue;
          const [gx, gy] = cell(g);
          for (let y = gy - 5; y <= gy + 5; y++) for (let x = gx - 5; x <= gx + 5; x++) { const o = { x: x * T, y: y * T }; if (dist(o, g) < 22 || g.sees(o) || g.sees({ x: o.x + 7, y: o.y }) || g.sees({ x: o.x - 7, y: o.y }) || g.sees({ x: o.x, y: o.y + 7 }) || g.sees({ x: o.x, y: o.y - 7 })) seen.add(x + ',' + y); }
        }
      }
      danger.push(seen);
    }
    const seen = new Set([sx + ',' + sy + ',0']), q = [[sx, sy, 0, null]];
    while (q.length) {
      const node = q.shift(), [x, y, t] = node;
      if (Math.abs(x - tx) + Math.abs(y - ty) <= 1) { const path = []; for (let n = node; n[3]; n = n[3]) path.unshift(n); return path.slice(0, 5); }
      if (t + 1 >= N) continue;
      for (let d = 0; d < 5; d++) {
        const nx = x + (d < 4 ? DX[d] : 0), ny = y + (d < 4 ? DY[d] : 0), k = nx + ',' + ny + ',' + (t + 1);
        if (seen.has(k) || solidAt(nx * 16 + 8, ny * 16 + 8) || danger[t].has(nx + ',' + ny) || danger[t + 1].has(nx + ',' + ny) || danger[t].has(x + ',' + y) || game.npcs.some(n => !n.flat && cell(n) + '' === nx + ',' + ny)) continue;
        seen.add(k); q.push([nx, ny, t + 1, node]);
      }
    }
    return null;
  }
  let plan = null;
  function stealth(target) {
    const p = game.player, guards = game.actors.filter(a => a.ai === 'patrol');
    if (dist(p, target) < 24) { plan = null; return false; }
    if (!plan || plan.until <= game.frame) { const path = sneak(target, guards) || [cell(p)]; plan = { path, from: game.frame, until: game.frame + 14 * Math.max(1, path.length) }; }
    const [x, y] = plan.path[Math.min(plan.path.length - 1, Math.floor((game.frame - plan.from) / 14))] || cell(p);
    walk({ x: x * T, y: y * T });
    return true;
  }
  function fight(skill) {
    const p = game.player;
    if (!skill) { hold(null); return; }
    if (p.hp < p.max * 0.35 && save.muday > 0) drinkMuday();
    if (!p.weapon) { const m = game.items.find(i => i.kind === 'mazaItem'); if (m) walk(m); return; }
    const list = foes().filter(f => f.ai !== 'patrol'); if (!list.length) { const b = game.items.find(i => i.kind === 'berry'); if (b && p.hp < p.max) walk(b); else hold(null); return; }
    const f = list.reduce((a, b) => dist(p, b) < dist(p, a) ? b : a), dx = f.x - p.x, dy = f.y - p.y;
    if (cur('horn') && !game.hornWait && dist(f, p) < 60) tap('horn');
    const threat = list.find(o => dist(o, p) < 46 && (o.wind > 0 || o.charging > 0 || o.dash > 0 || o.mode === 'charge'));
    if (threat && (game.frame >> 4) * 7 % 10 < skill) { const d = dirTo(threat, p), side = DX[threat.dir] ? (p.y > threat.y ? DOWN : UP) : (p.x > threat.x ? RIGHT : LEFT); const go = threat.charging || threat.dash || threat.mode === 'charge' ? side : d; hold(solidAt(p.x + 8 + DX[go] * 14, p.y + 8 + DY[go] * 14) ? OPP[side] : go); return; }
    const reach = p.weapon.reach + 8, align = Math.min(Math.abs(dx), Math.abs(dy)), far = Math.max(Math.abs(dx), Math.abs(dy));
    if (align < 8 && far < reach + 3) { const d = dirTo(p, f); if (p.dir !== d) hold(d); else { hold(null); if (p.cool === 0 && p.atk === 0 && f.inv === 0 && Math.random() < skill / 40) tap('attack'); } return; }
    walk(f);
  }
  function think(skill) {
    const t = step(), s = game.ts, p = game.player;
    const guards = game.actors.some(a => a.ai === 'patrol');
    const go = target => { if (!(guards && stealth(target))) walk(target); };
    if (t.type === 'talk') { const n = game.npcs.filter(o => s.left.has(o.id)).sort((a, b) => dist(a, p) - dist(b, p))[0]; if (!n) return; if (guards && stealth(n)) return; talkTo(n); }
    else if (t.type === 'reach') { if (cur('camo') && game.actors.some(a => a.wind > 0 && a.wind < 34)) hold(null); else go({ x: t.at[0] * T, y: t.at[1] * T }); }
    else if (t.type === 'collect') { const i = game.items.filter(o => o.goal).sort((a, b) => dist(a, p) - dist(b, p))[0]; if (i) go(i); }
    else if (t.type === 'tame') { const h = s.horses.find(o => o.calm < 3); if (h) talkTo(h); }
    else if (t.type === 'escort') { if (foes().length) fight(skill); else walk({ x: s.cart.x - 4, y: s.cart.y + 18 }); }
    else if (t.type === 'flags') { if (s.at) walk(s.at); else hold(null); }
    else if (t.type === 'waves') fight(skill);
    else if (t.type === 'survive') { const b = game.bolt; if (b && Math.hypot(p.x + 8 - b.x, p.y + 8 - b.y) < 26) hold(p.x + 8 > b.x ? (solidAt(p.x + 20, p.y + 8) ? LEFT : RIGHT) : (solidAt(p.x - 4, p.y + 8) ? RIGHT : LEFT)); else fight(skill); }
    else if (t.type === 'rhythm') { const n = s.notes.find(o => !o.done && Math.abs(o.at - s.t - 1) <= 2); if (n) tap('dir' + n.dir); }
    else if (t.type === 'ride') {
      /* Va hacia la altura con más espacio libre por delante, sin cruzarse con nada en el camino */
      const free = y => Math.min(240, ...game.hazards.filter(h => h.x > p.x - 14 && Math.abs(h.y - y) < 14).map(h => h.x - p.x));
      let best = p.y, score = free(p.y) + 20;
      for (const d of [UP, DOWN]) for (let y = p.y + DY[d] * 4, n = 1; y > 17 && y < 111; y += DY[d] * 4, n++) { if (free(y) < 16 + n * 6) break; const v = free(y) - n * 5; if (v > score) { best = y; score = v; } }
      hold(Math.abs(best - p.y) < 2 ? null : best > p.y ? DOWN : UP);
    }
  }
  /* skill: de 0 (no hace nada en combate) a 10 (rápido y esquiva casi todo) */
  function jugar(ch, diff = 2, skill = 8, limit = 60 * 60 * 9) {
    Object.assign(save, { diff, lvl: 1, xp: 0, active: [], muday: LEVELS[diff].muday, at: ch, best: 19 });
    game.fade = null; plan = null; openChapter(ch);
    let low = 1, deaths = 0, alerts = 0, wasAlert = false, prev = '', where = {}, still = 0, spot = [0, 0], muted = audio.ac; audio.ac = null;
    for (let f = 0; f < limit; f++) {
      if (game.state === 'PLAYING') { low = Math.min(low, game.player.hp / game.player.max); if (!game.dying && !game.alert && !game.fade) think(skill); else hold(null); if (Math.abs(game.player.x - spot[0]) + Math.abs(game.player.y - spot[1]) > 6) { spot = [game.player.x, game.player.y]; still = 0; } else if (++still > 300 && ['talk', 'escort'].includes(step().type) && !game.actors.some(a => a.ai === 'patrol')) { hold(still >> 4 & 3); if (still > 340) still = 0; } where[game.task] = (where[game.task] || 0) + 1; }
      else { hold(null); if (f % 3 === 0 && game.state !== 'VICTORY') tap('ok'); }
      if (game.state === 'GAMEOVER' && prev !== 'GAMEOVER') deaths++;
      if (game.alert && !wasAlert) alerts++;
      wasAlert = !!game.alert; prev = game.state;
      if (deaths > 12) { audio.ac = muted; return { ch: ch + 1, diff, FALLA: 'muere en paso ' + game.task }; }
      update();
      if (game.chapter !== ch || game.state === 'VICTORY') { hold(null); audio.ac = muted; return { ch: ch + 1, diff, ok: true, seg: Math.round(f / 60), deaths, alerts, low: Math.round(low * 100), lvl: save.lvl, pasos: Object.values(where).map(v => Math.round(v / 60)).join('/') }; }
    }
    hold(null); audio.ac = muted;
    return { ch: ch + 1, diff, FALLA: 'sin terminar', paso: game.task, estado: game.state, x: cell(game.player) + '', enemigos: foes().map(a => a.kind + cell(a)).join(' ') };
  }
  function quieto(ch, sec = 60) {
    openChapter(ch); hold(null); let seen = 0, first = null;
    for (let f = 0; f < sec * 60; f++) { if (game.state !== 'PLAYING' && game.state !== 'GAMEOVER' && f % 3 === 0) tap('ok'); update(); if (game.state === 'PLAYING') { first ??= game.task; seen = Math.max(seen, game.task); } if (game.state === 'GAMEOVER') return { ch: ch + 1, resultado: 'pierde', seg: Math.round(f / 60) }; }
    return { ch: ch + 1, resultado: seen > first || game.chapter !== ch ? 'AVANZA SOLO' : 'espera' };
  }
  return { revisar, jugar, quieto, think };
})();
