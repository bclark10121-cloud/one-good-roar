extends "res://tests/review_check.gd"
## Rides the twelve campus runs with the test rider and writes what follows from the ride into data/runs.json (0.10.0): the ways
## through the deck, round the stadium and round the bases, the rings with their heights, the start, and the times.
##   godot --headless --path . -s res://tools/map/bake_runs.gd [-- only=long_hill] [dry]        about a minute
## It uses the real game with everything that stops a ride. Ways by hand live in data/runs.json already. Prints RUNS baked.

const FILE := "res://data/runs.json"
const GarageBot := preload("res://tests/garage_bot.gd")
const Runs := preload("res://scripts/sim/runs.gd")
const Ride := preload("res://scripts/sim/ride.gd")
const RouteBot := preload("res://scripts/sim/route_bot.gd")
const RideInput := preload("res://scripts/sim/ride_input.gd")
const LAP: Array[Vector2] = [Vector2(28.5, 22), Vector2(28.5, 0), Vector2(29, -46), Vector2(20, -58), Vector2(-22, -58), Vector2(-27, -48), Vector2(-26.5, 50), Vector2(-20, 60.5), Vector2(16, 60.5), Vector2(27, 48), Vector2(28.5, 26)]
const DOOR := -4.4                ## meters before the door of the deck: a player of the band practices a little further out
const ROUND := 2.4                ## how far a way round the bases swings out between two of them

var _w: Object
var _data: Dictionary


func _parts() -> Array:
	return [["bake", _bake]]


func _bake() -> void:
	var only := ""
	var dry := false
	for a: String in OS.get_cmdline_user_args():
		only = a.trim_prefix("only=") if a.begins_with("only=") else only
		dry = dry or a == "dry"
	_m._on_slot_chosen(1, true)
	await _until(_riding, 200.0)
	_p.on = false
	_w = _p.world
	_data = JSON.parse_string(FileAccess.get_file_as_string(FILE))
	for r: Dictionary in _data.runs:
		if only != "" and r.id != only:
			continue
		if r.plan != "":
			r.line = _plan(r.id)
		_lay(r)
	if not dry:
		_write()
	var runs := Runs.new()
	runs.load_runs()
	for r: Dictionary in _data.runs:
		if only == "" or r.id == only:
			_time(r, runs)
	if not dry:
		_write()
	print("RUNS baked")


func _round(p: Vector2) -> Array:
	return [snappedf(p.x, 0.01), snappedf(p.y, 0.01)]


func _plan(id: String) -> Array:
	var out: Array = []
	match id:
		"deck_up", "deck_down":
			var way := GarageBot.up()
			way[0].y = DOOR
			if id == "deck_down":
				way.reverse()
			out = way.map(func(q: Vector2) -> Array: return _round(_w.garage.to_world(q)))
		"stadium":
			out = LAP.map(func(q: Vector2) -> Array: return _round(_w.stadium.to_world(q)))
		"bases":
			var s: Array[Vector2] = _p.whole.bases.spots
			var mid := (s[0] + s[2]) * 0.5
			var from := s[0] + (s[0] - s[1]).normalized() * 1.0 + (s[1] - s[2]).normalized() * -2.6
			out.append(_round(from))
			for turn: int in 2:
				for k: int in 4:
					var a := s[k]
					var b := s[(k + 1) % 4]
					if turn > 0 or k > 0:
						out.append(_round(a))
					out.append(_round(a.lerp(b, 0.5) + (a.lerp(b, 0.5) - mid).normalized() * ROUND))
			out.append(_round(s[0]))
	return out


## The rings, `gap` meters apart, as high as somebody who rides there from the start.
func _lay(r: Dictionary) -> void:
	var line := PackedVector2Array()
	for p: Array in r.line:
		line.append(Vector2(p[0], p[1]))
	var long := 0.0
	for k: int in range(1, line.size()):
		long += line[k].distance_to(line[k - 1])
	var high: float = _w.garage.floors[-1] if r.id == "deck_down" else _w.ground(line[0])
	var turn := (line[1] - line[0]).angle()
	r.start = _round(line[0]) + [snappedf(high, 0.01), snappedf(atan2(cos(turn), sin(turn)), 0.001)]
	var many := roundi(long / float(r.gap))
	var every := long / many
	r.rings = []
	var gone := 0.0
	var y: float = _w.height_at(line[0], high)
	for k: int in range(1, line.size()):
		var a := line[k - 1]
		var b := line[k]
		var l := a.distance_to(b)
		var steps := ceili(l / 0.25)
		for i: int in range(1, steps + 1):
			var p := a.lerp(b, float(i) / steps)
			y = _w.height_at(p, y)
			gone += l / steps
			if gone >= (r.rings as Array).size() * every + every - 0.01 and (r.rings as Array).size() < many:
				var to := line[-1] if k == line.size() - 1 else line[k + 1] if p.distance_to(b) < 2.0 else b
				var way := (to - p) if to.distance_to(p) > 0.2 else b - a
				r.rings.append(_round(p) + [snappedf(y, 0.01), snappedf(atan2(way.x, way.y), 0.001)])
	print("%s: %.0f m, %d rings, height %.1f to %.1f, stairs %d" % [r.id, long, many, high, y, 0])


func _time(r: Dictionary, runs: Object) -> void:
	r.bot = {}
	var least := INF
	for kind: String in Runs.RIDES:
		var got := ride_it(_w, runs, _p.wheels.rows[kind], r.id, kind)
		r.bot[kind] = snappedf(got.secs, 0.01)
		least = minf(least, got.secs)
		print("   %-8s %6.2f s  rings %d of %d  missed %d  farthest from the way %.1f m  letters %d  stairs %d" % [kind, got.secs, got.rings, (r.rings as Array).size(), got.missed, got.off, got.letters, got.stairs])
	r.times = (_data.rules.easy as Array).map(func(m: float) -> float: return snappedf(ceilf(r.bot.scooter * m * 10.0) / 10.0, 0.1))
	r.least = snappedf(least * 0.55, 0.1)


## The test rider on one run, from its flag to the ribbon. secs: 0 when it never got there.
static func ride_it(world: Object, runs: Object, cfg: Dictionary, id: String, kind: String, each := Callable()) -> Dictionary:
	var ride := Ride.new()
	ride.setup(cfg)
	var bot := RouteBot.new()
	var inp := RideInput.new()
	var s: Array = runs.row(id).start
	ride.place(Vector2(s[0], s[1]), s[3], world, s[2])
	bot.setup(runs.bot_line(id), float(cfg.top_speed))
	var out := {"secs": 0.0, "rings": 0, "missed": 0, "off": 0.0, "letters": 0, "stairs": 0, "events": []}
	if not runs.begin(id, kind):
		return out
	for k: int in 60 * 240:
		if runs.phase == "":
			break
		inp.clear()
		if not runs.holds():
			bot.steer(ride, inp)
		ride.step(inp, 1.0 / 60.0, world)
		for e: Dictionary in ride.events:
			out.stairs += int(e.type == "stairs_on")
		for e: Dictionary in runs.step(ride, 1.0 / 60.0):
			out.events.append(e)
			match str(e.type):
				"ring": out.rings = e.n
				"missed": out.missed += 1
				"done":
					out.secs = e.secs
					out.letters = runs._mine.length()
		if runs.phase == "run" and k % 30 == 0:
			out.off = maxf(out.off, runs._off(ride.pos))
		if each.is_valid():
			each.call(ride, runs)
	runs.forget()
	return out


func _write() -> void:
	var rows: Array = []
	for r: Dictionary in _data.runs:
		rows.append("  " + JSON.stringify(r, "", false))
	var out: Array = []
	for key: String in _data:
		if key != "runs":
			out.append(" %s: %s" % [JSON.stringify(key), JSON.stringify(_data[key], "", false)])
	var f := FileAccess.open(FILE, FileAccess.WRITE)
	f.store_string("{\n%s,\n \"runs\": [\n%s\n ]\n}\n" % [",\n".join(out), ",\n".join(rows)])
	f.close()
