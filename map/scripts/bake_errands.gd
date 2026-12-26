extends SceneTree
## Finds the places of the errands (W9, 0.7.0) and writes them into data/errands.json: each hall's spot of light on the
## nearest free piece of walk, the meters along the walks from every notice board, and free parking spaces with room for a
## car that needs many tries. Run: godot --headless --path . -s res://tools/map/bake_errands.gd [-- <world dir>]

const Grid := preload("res://tests/errand_grid.gd")
const FILE := "res://data/errands.json"
const TRIES := [[-160, 69], [-160, 110], [13, -189], [-103, -208], [-40, 101], [-368, -240], [-350, -190], [-239, -261], [-200, 60], [-334, -320], [40, -200]]
const APART := 38.0

var w


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var a := OS.get_cmdline_user_args()
	w = Grid.campus(root, a[0] if a.size() > 0 else "res://data/world/")
	var g := Grid.new()
	g.setup(w)
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(FILE))
	for h: Dictionary in d.halls:
		var was := Vector2(h.x, h.z)
		var p := _door(was)
		if p == Vector2.INF:
			print("no place for ", h.id)
			continue
		h.x = snappedf(p.x, 0.05)
		h.z = snappedf(p.y, 0.05)
		if p.distance_to(was) > 3.0:
			print("%s moved %.1f m to %s" % [h.id, p.distance_to(was), p])
	d.walk = {}
	for b: Dictionary in d.boards:
		var yaw := deg_to_rad(b.face)
		b.curb = _curb(b.curb)
		var stop := Vector2(b.x, b.z) + Vector2(sin(yaw), cos(yaw)) * 2.2
		print("%s: wood %s stop %s curb %s" % [b.id, _what(Vector2(b.x, b.z)), _what(stop), Grid.road_at(w, Vector2(b.curb[0], b.curb[1]))])
		var far := {}
		for h: Dictionary in d.halls:
			var line := g.walk(stop, Vector2(h.x, h.z))
			if line.size() > 1:
				far[h.id] = roundi(Grid.long(line))
		d.walk[b.id] = far
		var near: Array = far.keys().filter(func(id: String) -> bool: return far[id] >= d["class"].least and far[id] <= d["class"].most)
		print("  %d halls: %s" % [near.size(), far])
	for q: Dictionary in d.coffee.people:
		_seat(q)
		print("%s sits at %.1f %.1f, stop %.1f %.1f" % [q.id, q.x, q.z, q.stop[0], q.stop[1]])
	d.road = {}
	for b: Dictionary in d.boards:
		d.road[b.id] = {}
	var spots: Array = []
	for t: Array in TRIES:
		var got := _bay(Vector2(t[0], t[1]), spots)
		if got.is_empty():
			print("no space near ", t)
			continue
		var out: Array = []
		for b: Dictionary in d.boards:
			var line := g.road(Vector2(b.curb[0], b.curb[1]), Vector2(got.x, got.z) - Vector2(sin(deg_to_rad(got.face)), cos(deg_to_rad(got.face))) * 8.0)
			out.append(roundi(Grid.long(line)))
		print("space %s  by road %s" % [got, out])
		if out.any(func(m: int) -> bool: return m > 0):
			got.id = "space_%d" % (spots.size() + 1)
			for k: int in out.size():
				d.road[d.boards[k].id][got.id] = out[k]
			spots.append(got)
	d.spots = spots
	var file := FileAccess.open(FILE, FileAccess.WRITE)
	file.store_string(JSON.stringify(d, " ", false))
	file.close()
	print("ERRANDS bake done, %d halls, %d spaces" % [d.halls.size(), spots.size()])
	quit()


## The nearest place to a curb where a car can stand.
func _curb(at: Array) -> Array:
	var best := at
	var gap := INF
	for j: int in range(-24, 25):
		for i: int in range(-24, 25):
			var p := Vector2(at[0], at[1]) + Vector2(i, j) * 0.25
			var f := Vector2(sin(deg_to_rad(at[2])), cos(deg_to_rad(at[2])))
			var far := p.distance_to(Vector2(at[0], at[1]))
			if far < gap and Grid.road_at(w, p) and Grid.road_at(w, p + f) and Grid.road_at(w, p - f):
				gap = far
				best = [p.x, p.y, at[2]]
	return best


## Somebody with books on the grass beside a walk, looking at it.
func _seat(q: Dictionary) -> void:
	var near := Vector2(q.x, q.z)
	var gap := INF
	for j: int in range(-40, 41):
		for i: int in range(-40, 41):
			var p := near + Vector2(i, j) * 0.25
			var far := p.distance_to(near)
			if far >= gap or w.surface_at(p, w.ground(p)) != w.Kind.GRASS or w.collide(p, 1.1, w.ground(p)).z > 0.0:
				continue
			for k: int in 24:
				var way := Vector2.from_angle(TAU * k / 24.0)
				var on := p + way * 2.0
				if w.surface_at(on, w.ground(on)) == w.Kind.WALK and w.surface_at(p + way * 1.1, w.ground(p + way * 1.1)) == w.Kind.GRASS and w.collide(on, 0.6, w.ground(on)).z <= 0.0:
					gap = far
					q.x = snappedf(p.x, 0.05)
					q.z = snappedf(p.y, 0.05)
					q.face = roundi(rad_to_deg(atan2(way.x, way.y)))
					q.stop = [snappedf(on.x, 0.05), snappedf(on.y, 0.05)]
					break


func _what(p: Vector2) -> String:
	var y: float = w.ground(p)
	return "%s kind %d free %.2f" % [p.snappedf(0.1), w.surface_at(p, y), w.collide(p, 1.0, y).z]


## The free piece of walk nearest to the place the door has on the map.
func _door(p: Vector2) -> Vector2:
	var best := Vector2.INF
	var gap := INF
	for j: int in range(-60, 61):
		for i: int in range(-60, 61):
			var q := p + Vector2(i, j) * 0.25
			var far := q.distance_to(p)
			if far >= gap:
				continue
			var y: float = w.ground(q)
			if w.surface_at(q, y) in [w.Kind.WALK, w.Kind.BRICK] and w.collide(q, 0.9, y).z <= 0.0 and w.edge_dist(q) > 3.0:
				gap = far
				best = q
	return best


func _bay(near: Vector2, had: Array) -> Dictionary:
	var best := {}
	var gap := 60.0
	for j: int in range(-60, 61):
		for i: int in range(-60, 61):
			var p := near + Vector2(i, j) * 0.75
			var far := p.distance_to(near)
			if far >= gap or w.surface_at(p, w.ground(p)) != w.Kind.ROAD:
				continue
			if had.any(func(s: Dictionary) -> bool: return Vector2(s.x, s.z).distance_to(p) < APART):
				continue
			for k: int in 24:
				var yaw := TAU * k / 24.0
				if _fits(p, yaw):
					gap = far
					best = {"id": "", "x": snappedf(p.x, 0.05), "z": snappedf(p.y, 0.05), "face": roundi(rad_to_deg(yaw))}
					break
	return best


## A curb ahead, room for a car on both sides and a wide free place behind to go back and forth.
func _fits(p: Vector2, yaw: float) -> bool:
	var f := Vector2(sin(yaw), cos(yaw))
	var s := Vector2(f.y, -f.x)
	for x: float in [-3.0, 0.0, 3.0]:
		var q := p + f * 4.0 + s * x
		if w.surface_at(q, w.ground(q)) == w.Kind.ROAD:
			return false
	for u: float in [2.5, 1.0, 0.0, -1.0, -2.5, -4.0, -6.0, -8.0, -10.0, -12.0]:
		for x: float in [-4.6, -3.0, -1.5, 0.0, 1.5, 3.0, 4.6]:
			var q := p + f * u + s * x
			var y: float = w.ground(q)
			if w.surface_at(q, y) != w.Kind.ROAD or w.collide(q, 0.9, y).z > 0.0:
				return false
	return true
