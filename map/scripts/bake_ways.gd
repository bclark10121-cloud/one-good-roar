extends "res://tests/tour_game.gd"
## Bakes data/ways.json, the net of walks and streets the guide rides on (Q4, 0.10.0), and where it stops at every place of the map.
##   <godot> --headless --path . -s res://tools/map/bake_ways.gd [-- <debug file.json>]
## The lines are those of data/world/walks.json, the bridges, both parking decks and the stadium. A line is cut where something stands
## on it, and two lines are joined where a rider gets from one to the other. What stays apart gets a way over the ground, found on a
## net of 1 m cells. Every piece of the result was ridden here at walking pace with room at both sides. Run it again after the ground,
## a wall or a bench has moved.

const Ways := preload("res://scripts/sim/ways.gd")
const OUT := "res://data/ways.json"
const GarageBot := preload("res://tests/garage_bot.gd")
const Garage2Bot := preload("res://tests/garage2_bot.gd")
const StadiumBot := preload("res://tests/stadium_bot.gd")
const ROOM := 0.62            ## the free circle round the rider, who is 0.35 to 0.4
const EDGE := 1.0             ## meters to the end of the map
const STEP := 0.4             ## meters between two looks
const RISE := 0.42            ## the most it may go up or down in one of them
const REACH := 8.0            ## a line is joined to another one this close
const AGAIN := 24.0           ## meters between two joints of lines side by side
const LEAST := 3.0            ## shorter pieces are left out
const MOVER := 2.6            ## the chair and the car may stand on any of their spots
const SAVE := 14.0            ## a joint stays when the way without it is this much longer
## Names of places that have their story under another one, and places to ride along instead of to look at.
const SAME := {"flowers_hall": "cb_s_bank_arena", "lane_field": "baseball_field", "kennedy_douglass": "kennedy_douglass_center", "fountain_luckey_crocker": ""}
const ALONG: Array[String] = ["court_street_downtown", "wood_avenue_homes"]
const OUTSIDE := [[-381, -203], [-396, -216.5], [-416.5, -221], [-416.2, -232.5], [-427, -238], [-426.5, -246], [-438, -298], [-497, -313.8], [-548.5, -291.5], [-574.6, -193], [-553, -160], [-541, -151], [-516, -141], [-514, -128]]   ## round the stadium, no line of the map
const FIELD_IN := [[-548, -130], [-565, -168], [-580, -188], [-600, -212], [-2.6, 82], [-2.6, 72], [-3, 40], [-4, 8], [3, 3]]     ## in meters along the two foul lines where x is over -400
const FIELD_OUT := [[27, 27], [40, -6], [70, -2.6], [81, -2.8], [86, 4], [-544, -297], [-497, -313.8], [-438, -298]]
enum {WALK, ROAD, STEPS, LINK, GRASS, DECK}


var world: Object
var at := PackedVector2Array()
var high := PackedFloat32Array()
var kind := PackedByteArray()
var piece := PackedInt32Array()
var runs: Array[Vector2i] = []             ## first point and count of each piece
var links: Array[Vector2i] = []
var _movers: Array[Vector2] = []
var _hash: Dictionary = {}
var _boss := PackedInt32Array()
var places: Dictionary = {}
var _big := -1


func go() -> void:
	var t := Time.get_ticks_msec()
	_p.set_process(false)
	_p.fair.force("on")
	world = _p.world
	var spots: Dictionary = _p._json("res://data/moving_spots.json")
	for k: String in ["chair", "car"]:
		for s: Dictionary in spots[k]:
			_movers.append(Vector2(s.x, s.z))
	_lines()
	print("pieces %d, points %d, %d ms" % [runs.size(), at.size(), Time.get_ticks_msec() - t])
	_join()
	print("joints %d, %d ms" % [links.size(), Time.get_ticks_msec() - t])
	_groups()
	_bridge()
	_big = _main()
	print("bridged, %d ms" % (Time.get_ticks_msec() - t))
	_thin()
	_groups()
	_big = _main()
	print("joints that stay %d, %d ms" % [links.size(), Time.get_ticks_msec() - t])
	_find_places()
	_write()
	print("%d ms" % (Time.get_ticks_msec() - t))


func free_at(p: Vector2, y: float, room := ROOM) -> bool:
	if world.collide(p, room, y).z > 0.0 or world.edge_dist(p) < EDGE:
		return false
	for q: Vector2 in _movers:
		if p.distance_squared_to(q) < MOVER * MOVER:
			return false
	return true


## The height at the end of a straight way, NAN when a rider does not get there.
func sweep(a: Vector2, y: float, b: Vector2, room := ROOM) -> float:
	var n := maxi(1, ceili(a.distance_to(b) / STEP))
	for i: int in range(1, n + 1):
		var p := a.lerp(b, float(i) / n)
		var to: float = world.height_at(p, y)
		if absf(to - y) > RISE or not free_at(p, to, room):
			return NAN
		y = to
	return y


# ---------- the lines ----------

func _lines() -> void:
	for d: Dictionary in _p._json("res://data/world/decks.json"):
		var l := _vec(d.line)
		l.insert(0, l[0] + (l[0] - l[1]).normalized() * 3.0)
		l.append(l[-1] + (l[-1] - l[-2]).normalized() * 3.0)
		_cut(l, DECK, NAN, [d.y[0], d.y[-1]])
	var g: Object = world.garages[0]
	for line: Array in [GarageBot.up(), GarageBot.bridge(1.0), GarageBot.bridge(-1.0)]:
		var l := PackedVector2Array()
		for q: Vector2 in line:
			l.append(g.to_world(q))
		_cut(l, DECK, 29.52 if line[0].y < -20.0 else NAN)
	g = world.garages[1]
	var up := PackedVector2Array()
	for q: Vector2 in Garage2Bot.climb():
		up.append(g.to_world(q))
	_cut(up, DECK, NAN)
	for line: Array[Vector2] in [StadiumBot.TOUR, StadiumBot.HOME]:
		var l := PackedVector2Array()
		for q: Vector2 in line:
			l.append(world.stadium.to_world(q))
		_cut(l, WALK, NAN)
	_cut(_vec(OUTSIDE), GRASS, NAN)
	var bases := PackedVector2Array(_p.whole.bases.spots)
	bases.append(bases[0])
	_cut(bases, GRASS, NAN)
	var park: Dictionary = _p._json("res://data/ball_park.json")
	for l: PackedVector2Array in [_vec(FIELD_IN), _vec(FIELD_OUT)]:      # the two ways in, as tests/fields_check.gd rides them
		for i: int in l.size():
			if l[i].x > -400.0:
				l[i] = Vector2(park.home[0], park.home[1]) + Vector2(park.third[0], park.third[1]) * l[i].x + Vector2(park.first[0], park.first[1]) * l[i].y
		_cut(l, GRASS, NAN)
	for r: Dictionary in _p._json("res://data/world/walks.json"):
		var l := _vec(r.line)
		if Array(l).any(func(q: Vector2) -> bool: return world.edge_dist(q) > 0.0):
			_cut(l, {"walk": WALK, "road": ROAD, "steps": STEPS}[r.kind], NAN)


func _vec(rows: Array) -> PackedVector2Array:
	var out := PackedVector2Array()
	for q: Array in rows:
		out.append(Vector2(q[0], q[1]))
	return out


## Points along one line, a new piece after each spot where nobody gets through.
func _cut(l: PackedVector2Array, k: int, y0: float, deck := []) -> void:
	var from := at.size()
	var y := y0
	var was := Vector2.INF
	for i: int in l.size() - 1:
		var n := maxi(1, ceili(l[i].distance_to(l[i + 1])))
		for j: int in range(0 if i == 0 else 1, n + 1):
			var p := l[i].lerp(l[i + 1], float(j) / n)
			var ok: bool = world.edge_dist(p) > EDGE
			if ok:
				if is_nan(y):
					y = world.ground(p)
					if not deck.is_empty() and i > 0 and absf(world.height_at(p, deck[0]) - deck[0]) < 0.3:
						y = world.height_at(p, deck[0])
				var to: float = world.height_at(p, y)
				ok = free_at(p, to) and (was == Vector2.INF or not is_nan(sweep(was, y, p)))
				if not ok:                    # a little to the side maybe
					for side: float in [0.4, -0.4, 0.8, -0.8, 1.2, -1.2]:
						var q := p + (l[i + 1] - l[i]).normalized().orthogonal() * side
						if free_at(q, world.height_at(q, y)) and (was == Vector2.INF or not is_nan(sweep(was, y, q))):
							p = q
							ok = true
							break
			if not ok:
				from = _close(from)
				was = Vector2.INF
				y = NAN
				continue
			y = world.height_at(p, y)
			at.append(p)
			high.append(y)
			kind.append(k)
			piece.append(runs.size())
			was = p
	_close(from)


func _close(from: int) -> int:
	var n := at.size() - from
	if n >= 2 and float(n) >= LEAST:
		runs.append(Vector2i(from, n))
		return at.size()
	at.resize(from)
	high.resize(from)
	kind.resize(from)
	piece.resize(from)
	return from


# ---------- where they meet ----------

func _cell(p: Vector2) -> Vector2i:
	return Vector2i((p / REACH).floor())


func _join() -> void:
	_hash.clear()
	for i: int in at.size():
		var c := _cell(at[i])
		if not _hash.has(c):
			_hash[c] = PackedInt32Array()
		var l: PackedInt32Array = _hash[c]
		l.append(i)
		_hash[c] = l
	for a: int in runs.size():
		var open: Dictionary = {}          # other piece -> [distance, my point, its point, my first point]
		var r := runs[a]
		for i: int in range(r.x, r.x + r.y):
			var near: Dictionary = {}
			var c := _cell(at[i])
			for x: int in range(-1, 2):
				for z: int in range(-1, 2):
					for j: int in _hash.get(c + Vector2i(x, z), PackedInt32Array()):
						var b := piece[j]
						if b <= a or absf(high[j] - high[i]) > 1.5:
							continue
						var far := at[i].distance_to(at[j])
						if far < REACH and (not near.has(b) or far < near[b][0]):
							near[b] = [far, i, j]
			for b: int in open.keys():
				if not near.has(b) or i - int(open[b][3]) > AGAIN:
					_link(open[b])
					open.erase(b)
			for b: int in near:
				if not open.has(b):
					open[b] = near[b] + [i]
				elif near[b][0] < open[b][0] - 0.05:
					open[b] = near[b] + [open[b][3]]
		for b: int in open:
			_link(open[b])


func _link(o: Array) -> bool:
	var i: int = o[1]
	var j: int = o[2]
	if o[0] > 0.3:
		var y := sweep(at[i], high[i], at[j])
		if is_nan(y) or absf(y - high[j]) > 0.5:
			return false
		var n := ceili(o[0] / 0.5)
		var grass := 0
		for k: int in n:
			var p := at[i].lerp(at[j], (k + 0.5) / n)
			grass += int(world.surface_at(p, high[i]) == 0)
		if float(grass) / n > 0.4 and o[0] > 3.5:
			return false
	elif absf(high[i] - high[j]) > 0.5:
		return false
	links.append(Vector2i(i, j))
	return true


# ---------- what hangs together ----------

func _find(i: int) -> int:
	while _boss[i] != i:
		_boss[i] = _boss[_boss[i]]
		i = _boss[i]
	return i


## Lines that belong together.
func _groups() -> void:
	_boss.resize(runs.size())
	for i: int in runs.size():
		_boss[i] = i
	for l: Vector2i in links:
		_boss[_find(piece[l.x])] = _find(piece[l.y])


func _main() -> int:
	var many: Dictionary = {}
	for i: int in runs.size():
		many[_find(i)] = int(many.get(_find(i), 0)) + runs[i].y
	var best := -1
	for g: int in many:
		if best < 0 or many[g] > many[best]:
			best = g
	return best


## A group of its own gets a way over the ground to the big one. Three tries, from its closest points.
func _bridge() -> void:
	var tried: Dictionary = {}
	while true:
		var big := _main()
		var near: Dictionary = {}
		for i: int in at.size():
			var g := _find(piece[i])
			if g == big or tried.has(g):
				continue
			var c := _cell(at[i])
			for x: int in range(-9, 10):
				for z: int in range(-9, 10):
					for j: int in _hash.get(c + Vector2i(x, z), PackedInt32Array()):
						if _find(piece[j]) == big and absf(high[i] - high[j]) < 4.0:
							var far := at[i].distance_to(at[j])
							if not near.has(g) or far < near[g][0]:
								near[g] = [far, i, j]
		if near.is_empty():
			return
		for g: int in near:
			tried[g] = true
			var i: int = near[g][1]
			var j: int = near[g][2]
			var ok := _over(i, j)
			print("  a group at %s, %.0f m off: %s" % [at[i], near[g][0], "joined" if ok else "left out"])
			if ok:
				break
		_groups()


## A way over the ground to a place no line comes close to.
func _reach_out(book: Vector2, mid: Vector2, r: float) -> bool:
	var goal := Vector2.INF
	var to := book if book != Vector2.INF else mid
	for far: float in ([1.9, 2.5, 3.2] if book != Vector2.INF else [4.0, 6.0, 8.0, r * 0.6, r * 0.8, r]):
		for k: int in 24:
			var p := to + Vector2.from_angle(TAU * k / 24.0) * far
			if free_at(p, world.ground(p)) and (goal == Vector2.INF or p.distance_to(mid) < goal.distance_to(mid) - 0.5):
				goal = p
		if goal != Vector2.INF:
			break
	if goal == Vector2.INF:
		return false
	var near: Array[int] = []
	for i: int in at.size():
		if _in_net(i) and kind[i] != DECK and at[i].distance_to(goal) < 90.0:
			near.append(i)
	near.sort_custom(func(a: int, b: int) -> bool: return at[a].distance_squared_to(goal) < at[b].distance_squared_to(goal))
	if near.is_empty():
		return false
	at.append(goal)
	high.append(world.ground(goal))
	kind.append(LINK)
	piece.append(runs.size())
	runs.append(Vector2i(at.size() - 1, 1))
	_boss.append(_big)
	var end := at.size() - 1
	for i: int in [near[0], near[near.size() / 4], near[near.size() / 2]]:
		if _over(i, end):
			_boss[runs.size() - 1] = _big
			return true
	return false


func _over(i: int, j: int) -> bool:
	var patch := Ways.Patch.new(world, at[i], at[j], high[i], ROOM, 18.0)
	while not patch.ready:
		patch.work(100000)
	if patch.line.size() < 2:
		return false
	var line := _soft(patch.line, high[i])
	var from := at.size()
	var y := high[i]
	for k: int in line.size():
		if k > 0:
			y = sweep(line[k - 1], y, line[k], 0.5)
			if is_nan(y):
				_drop(from)
				return false
		at.append(line[k])
		high.append(y)
		kind.append(LINK)
		piece.append(runs.size())
	if absf(y - high[j]) > 0.6:
		_drop(from)
		return false
	runs.append(Vector2i(from, at.size() - from))
	_boss.append(runs.size() - 1)
	links.append(Vector2i(i, from))
	links.append(Vector2i(at.size() - 1, j))
	return true


func _drop(from: int) -> void:
	at.resize(from)
	high.resize(from)
	kind.resize(from)
	piece.resize(from)


## The stairs of the cells become a line somebody would ride, as far as there is room.
func _soft(line: PackedVector2Array, y: float) -> PackedVector2Array:
	for turn: int in 12:
		for k: int in range(1, line.size() - 1):
			var p := (line[k - 1] + line[k] * 2.0 + line[k + 1]) * 0.25
			if free_at(p, world.height_at(p, y)):
				line[k] = p
	return line


## Of the joints only those that save a detour stay.
func _thin() -> void:
	var net := AStar2D.new()
	var big := _main()
	for i: int in at.size():
		if _find(piece[i]) == big:
			net.add_point(i, at[i])
	for r: Vector2i in runs:
		if net.has_point(r.x):
			for i: int in range(r.x, r.x + r.y - 1):
				net.connect_points(i, i + 1)
	var rows := links.filter(func(l: Vector2i) -> bool: return net.has_point(l.x) and net.has_point(l.y))
	rows.sort_custom(func(a: Vector2i, b: Vector2i) -> bool: return at[a.x].distance_squared_to(at[a.y]) < at[b.x].distance_squared_to(at[b.y]))
	links.clear()
	for l: Vector2i in rows:
		var d := at[l.x].distance_to(at[l.y])
		var way := net.get_point_path(l.x, l.y)
		var far := 0.0
		for k: int in way.size() - 1:
			far += way[k].distance_to(way[k + 1])
		if way.is_empty() or far > d * 1.5 + SAVE:
			net.connect_points(l.x, l.y)
			links.append(l)


# ---------- the places ----------

func _find_places() -> void:
	var stories: Dictionary = {}
	for r: Dictionary in _p.stops.stories.rows:
		stories[r.id] = Vector2(r.x, r.z)
	var streets: Dictionary = {}
	for r: Dictionary in _p._json("res://data/streets.json").streets:
		streets[r.name] = true
	for p: Dictionary in _p.places():
		var mid := Vector2(p.x, p.z)
		if not Geometry2D.is_point_in_polygon(mid, world.bounds):
			continue
		var got := {}
		if streets.has(p.name) or ALONG.has(p.id):
			got = _on_street(mid)
		else:
			var spot: Vector2 = stories.get(SAME.get(p.id, p.id), Vector2.INF)
			if spot == Vector2.INF:
				spot = _stop_by(mid, float(p.r))
			got = _before(spot, mid, float(p.r))
			if got.is_empty() and _reach_out(spot, mid, float(p.r)):
				got = _before(spot, mid, float(p.r))
		if got.is_empty():
			print("  no way to %s at %s" % [p.id, mid])
			continue
		places[p.id] = got


func _in_net(i: int) -> bool:
	return _find(piece[i]) == _big


func _on_street(mid: Vector2) -> Dictionary:
	var best := -1
	for i: int in at.size():
		if _in_net(i) and kind[i] != DECK and (best < 0 or at[i].distance_squared_to(mid) < at[best].distance_squared_to(mid)):
			best = i
	if best < 0 or at[best].distance_to(mid) > 40.0:
		return {}
	return {"at": at[best], "y": high[best], "face": 999.0, "join": best}


## A stop with something to do there, for a place without a story.
func _stop_by(mid: Vector2, r: float) -> Vector2:
	var best := Vector2.INF
	var share := 1.0
	for row: Dictionary in _p.stops.list._rows:
		if row.kind in ["greek", "stars", "dorm", "food", "stadium"]:
			var s: float = row.at.distance_to(mid) / (r + 4.0)
			if s < share:
				share = s
				best = row.at
	return best


## Where a rider stops and looks at it: at its book, or on the nearest walk and a few meters closer. The last meters lead
## straight to it, so the ride looks there when it stops.
func _before(book: Vector2, mid: Vector2, r: float) -> Dictionary:
	var spots: Array[Vector2] = []
	if book != Vector2.INF:
		for far: float in [1.8, 2.1, 2.4]:       # beside the book, not on it
			for k: int in 16:
				spots.append(book + Vector2.from_angle(TAU * k / 16.0) * far)
	var best := {}
	var least := INF
	var walks: Array[int] = []
	for i: int in at.size():
		if _in_net(i) and kind[i] != DECK and kind[i] != STEPS and at[i].distance_to(book if book != Vector2.INF else mid) < 45.0 + (0.0 if book != Vector2.INF else r):
			walks.append(i)
	if book == Vector2.INF:
		walks.sort_custom(func(a: int, b: int) -> bool: return at[a].distance_squared_to(mid) < at[b].distance_squared_to(mid))
		for i: int in walks.slice(0, 40):
			var way := (mid - at[i]).normalized()
			for far: float in [4.0, 3.0, 2.0, 1.0, 0.0]:
				if at[i].distance_to(mid) - far > 3.0:
					spots.append(at[i] + way * far)
	for s: Vector2 in spots:
		if world.edge_dist(s) < EDGE:
			continue
		var look := (mid - s).normalized()
		for i: int in walks:
			var far := at[i].distance_to(s)
			if far > 14.0:
				continue
			var off := absf((s - at[i]).angle_to(look)) if far > 0.4 else 1.0
			var cost := far * 0.5 + off * 5.0 + (absf(far - 4.0) if far < 4.0 else 0.0) + (0.0 if book != Vector2.INF else s.distance_to(mid) * 0.4)
			if cost >= least:
				continue
			var y: float = sweep(at[i], high[i], s) if far > 0.05 else high[i]
			if is_nan(y) or not free_at(s, y):
				continue
			least = cost
			best = {"at": s, "y": y, "face": rad_to_deg(look.angle_to(Vector2.DOWN)), "join": i}
	return best


# ---------- the file ----------

## Only the points a line needs, in decimeters, each from the one before.
func _write() -> void:
	var keep: Dictionary = {}
	for l: Vector2i in links:
		keep[l.x] = true
		keep[l.y] = true
	for id: String in places:
		keep[places[id].join] = true
	var number: Dictionary = {}
	var lines: Array = []
	var many := 0
	for r: Vector2i in runs:
		if not _in_net(r.x) :
			continue
		var pts: Array[int] = [r.x]
		_slim(r.x, r.x + r.y - 1, keep, pts)
		# a dead end with no joint past it is left out
		while pts.size() > 1 and not keep.has(pts[-1]) and at[pts[-1]].distance_to(at[pts[-2]]) < 0.0:
			pts.pop_back()
		var row: Array = [int(kind[r.x])]
		var was := Vector3i.ZERO
		for i: int in pts:
			var q := Vector3i(roundi(at[i].x * 10.0), roundi(at[i].y * 10.0), roundi(high[i] * 10.0))
			row.append_array([q.x - was.x, q.y - was.y, q.z - was.z])
			was = q
			number[i] = many
			many += 1
		lines.append(row)
	var joints: Array = []
	for l: Vector2i in links:
		joints.append_array([number[l.x], number[l.y]])
	var spots: Dictionary = {}
	for id: String in places:
		var q: Dictionary = places[id]
		spots[id] = [snappedf(q.at.x, 0.01), snappedf(q.at.y, 0.01), snappedf(q.y, 0.01), roundf(q.face), number[q.join]]
	var text := JSON.stringify({"v": 1, "credit": "Map data (c) OpenStreetMap contributors, ODbL 1.0.",
		"about": "Made by tools/map/bake_ways.gd. lines: the kind (0 walk, 1 street, 2 stairs, 3 over the ground, 5 deck), then x, z and height of each point in decimeters from the point before. joints: pairs of points. cost: how long a meter counts on each kind. places: x, z, height, degrees it looks to (999: a street, either way) and the point of the net before it.",
		"cost": [1.0, 1.15, 2.6, 1.8, 2.0, 1.3], "places": spots, "joints": joints, "lines": lines})
	FileAccess.open(OUT, FileAccess.WRITE).store_string(text)
	print("ways.json: %d lines, %d points, %d joints, %d places, %d bytes" % [lines.size(), many, joints.size() / 2, spots.size(), text.length()])


func _slim(a: int, b: int, keep: Dictionary, out: Array[int]) -> void:
	var from := a
	for i: int in range(a + 1, b + 1):
		if i == b or keep.has(i):
			_split(from, i, out)
			from = i


func _split(a: int, b: int, out: Array[int]) -> void:
	var worst := 0.12
	var mid := -1
	for i: int in range(a + 1, b):
		var q := Geometry2D.get_closest_point_to_segment(at[i], at[a], at[b])
		var far := q.distance_to(at[i])
		var h := absf(lerpf(high[a], high[b], float(i - a) / (b - a)) - high[i]) * 0.2     # a height only tells the floors apart
		if maxf(far, h) > worst:
			worst = maxf(far, h)
			mid = i
	if mid < 0:
		out.append(b)
		return
	_split(a, mid, out)
	_split(mid, b, out)
