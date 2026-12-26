extends SceneTree
## Bakes everything the ground needs into data/world/ground.res: the ground net, walk strips, plazas, steps, walls,
## fences, bridge decks, the mowing maps and the street map. Run it after tools/map/bake_world.py and streets.py:
##   godot --headless --path . --import
##   godot --headless --path . -s res://tools/map/bake_ground.gd
## tests/world_look.gd and tests/cost_look.gd fail while this file is older than what it was made from.

const World := preload("res://scripts/sim/world.gd")
const WorldView := preload("res://scripts/view/world_view.gd")
const TerrainMesh := preload("res://scripts/view/terrain_mesh.gd")
const StairsMesh := preload("res://scripts/view/stairs_mesh.gd")
const DATA := "res://data/world/"
const SOURCES: Array[String] = ["res://data/streets.json", DATA + "world.json", DATA + "height.bin", DATA + "surface.bin", DATA + "edges.bin",
	DATA + "buildings.json", DATA + "walks.json", DATA + "paint.json", DATA + "edges_town.bin", DATA + "stairs.json", DATA + "walls.json", DATA + "decks.json",
	"res://scripts/view/terrain_mesh.gd", "res://scripts/view/stairs_mesh.gd", "res://tools/map/bake_ground.gd"]
const LAWN_STEP := 2         ## meters a cell of the mowing map near the ride
const LAWN_FAR := 4
const STREET_STEP := 4.0
const STREET_REACH := 16.0
const FAR_JOIN := 10         ## far ground with fewer triangles a piece than this is joined into one mesh
const BLOCK_TRIS := 300      ## a hilly block with more triangles than this stays in parts, or its half out of sight would cost more than it saves
const RIM_UP := 0.07         ## as high as a walk
const RIM_IN := 0.05         ## the rim runs this far under the walls
const RIM_OVER := 0.05       ## and this far over the lawn
const RIM_DEEP := 0.5
const RIM_STEP := 1.0
const HABITAT := Vector3(82.0, -4.0, 25.0)   ## its tall fence is drawn by the lion habitat

var _world: World
var _homes: Array[Dictionary] = []
var _rows: Array[Dictionary] = []


func _initialize() -> void:
	var t: int = Time.get_ticks_msec()
	_world = World.new()
	if not _world.load_world():
		print("BAKE world does not load: ", _world.error)
		quit(1)
		return
	_read_homes()
	var stairs: Array = _json(DATA + "stairs.json")
	var net: TerrainMesh = TerrainMesh.new()
	net.build(_world, _json(DATA + "walks.json"), _json(DATA + "paint.json"))
	var done: Dictionary = {}
	var tiles: Dictionary = {}               # Vector2i -> the rows of that 64 m chunk
	var thin: Array = []
	for key: Vector2i in net.chunks:
		if done.has(net.chunks[key]) or net.chunks[key].i.is_empty():
			continue
		done[net.chunks[key]] = true
		var kind: String = "far"
		if net.plain.has(key):
			var side: float = TerrainMesh.TILE * TerrainMesh.STEP
			var box: Rect2 = Rect2(net.x0 + key.x * side, net.z0 + key.y * side, side, side)
			kind = "near"
			for s: Dictionary in stairs:
				for k: int in 5:
					if box.has_point(Vector2(s.a[0], s.a[1]).lerp(Vector2(s.b[0], s.b[1]), k * 0.25)):
						kind = "near_cut"
			var was: int = _rows.size()
			_mesh("plain", net.arrays(key, true))
			_mesh(kind, net.arrays(key))
			if _rows.size() < was + 2:            # all of it lies in the hole under the stadium, or hardly a corner is left
				for row: Dictionary in _rows.slice(was):
					row.box = (row.mesh as ArrayMesh).get_aabb()
				continue
			# one box for both, so both measure their distance from the same point and always switch together
			var one: AABB = (_rows[-1].mesh as ArrayMesh).get_aabb().merge((_rows[-2].mesh as ArrayMesh).get_aabb())
			_rows[-1].box = one
			_rows[-2].box = one
			tiles[key] = [_rows[-1], _rows[-2]]
		elif net.chunks[key].i.size() < FAR_JOIN * 3:
			thin.append(net.arrays(key))
		else:
			_mesh(kind, net.arrays(key))
	if not thin.is_empty():
		_mesh("far", TerrainMesh.joined(thin))
	if not _blocks(net, tiles):
		quit(1)
		return
	var steps: StairsMesh = StairsMesh.new()
	steps.shade_at = _shade_at
	steps.streets = (_json("res://data/streets.json") as Dictionary).streets
	steps.build(_world, stairs, _json(DATA + "walls.json"), _json(DATA + "decks.json"), [HABITAT])
	_rims(steps)
	_bends(steps, stairs)
	for kind: String in steps.kinds:
		for key: Vector2i in steps.kinds[kind]:
			_mesh(kind, steps.arrays(steps.kinds[kind][key]))
	var near: Array = _world.info.ground_near.box
	var far: Array = _world.info.ground_far.box
	var far_box: Vector4 = Vector4(far[0], far[1], far[2], far[3])
	var pack: Resource = Resource.new()
	# the mowing map of campus stays as it was. Those of the towns are pasted round it
	var core: Vector4 = Vector4(near[0], near[1], near[2], near[3])
	var whole: Vector4 = core
	for town: Dictionary in _world.info.get("towns", []):
		var b: Array = town.ground_near.box
		whole = Vector4(minf(whole.x, b[0]), minf(whole.y, b[1]), maxf(whole.z, b[2]), maxf(whole.w, b[3]))
	var lawns: Image = Image.create(int(whole.z - whole.x) / LAWN_STEP, int(whole.w - whole.y) / LAWN_STEP, false, Image.FORMAT_R8)
	for box: Vector4 in (_world.info.get("towns", []) as Array).map(func(t: Dictionary) -> Vector4: return Vector4(t.ground_near.box[0], t.ground_near.box[1], t.ground_near.box[2], t.ground_near.box[3])) + [core]:
		var one: Image = _mowing(box, LAWN_STEP)
		lawns.blit_rect(one, Rect2i(Vector2i.ZERO, one.get_size()), Vector2i(roundi((box.x - whole.x) / LAWN_STEP), roundi((box.y - whole.y) / LAWN_STEP)))
	pack.set_meta("lawn_near", lawns)
	pack.set_meta("lawn_box", whole)
	pack.set_meta("lawn_far", _mowing(far_box, LAWN_FAR))
	pack.set_meta("street", _streets(far_box))
	pack.set_meta("meshes", _rows)
	var from: Dictionary = {}
	for path: String in SOURCES:
		from[path] = WorldView.mark(path)
	pack.set_meta("from", from)
	var err: Error = ResourceSaver.save(pack, WorldView.PACK, ResourceSaver.FLAG_COMPRESS)
	var sum: Dictionary = {}
	for row: Dictionary in _rows:
		sum[row.kind] = (sum.get(row.kind, Vector2i.ZERO) as Vector2i) + Vector2i(1, row.tris)
	print("meshes and triangles by kind ", sum)
	print("BAKE ground %s, %d KB, %.1f s" % ["ok" if err == OK else "FAILED " + error_string(err), FileAccess.get_file_as_bytes(WorldView.PACK).size() / 1024, (Time.get_ticks_msec() - t) / 1000.0])
	quit(0 if err == OK else 1)


## Joins the plain chunks 2 by 2 and 4 by 4 for the views from further off. "id" names a block and "up" the block that takes
## over from a chunk or a smaller block. False when a block would come so close that exact ground
## lies under it or beside it.
func _blocks(net: TerrainMesh, tiles: Dictionary) -> bool:
	var under: Dictionary = {}               # Vector2i -> the rows that a bigger block takes over from
	for key: Vector2i in tiles:
		under[key] = tiles[key]
	for level: int in WorldView.BLOCKS.size():
		var side: int = 2 << level
		var sets: Dictionary = {}
		for key: Vector2i in tiles:
			var at: Vector2i = Vector2i(floori(float(key.x) / side), floori(float(key.y) / side))
			if not sets.has(at):
				sets[at] = [] as Array[Vector2i]
			sets[at].append(key)
		for at: Vector2i in sets:
			var keys: Array[Vector2i] = sets[at]
			var parts: Array = []
			for key: Vector2i in keys:
				for row: Dictionary in under[key]:
					if not parts.has(row):
						parts.append(row)
			if keys.size() < 2 or (level > 0 and parts.size() == 1):
				continue                         # nothing to join
			var one: Array = net.block(keys)
			if (one[Mesh.ARRAY_INDEX] as PackedInt32Array).size() > BLOCK_TRIS * 3:
				continue
			_mesh("block", one)
			var block: Dictionary = _rows[-1]
			block.box = (block.mesh as ArrayMesh).get_aabb()
			block.level = level
			block.id = _rows.size()
			for row: Dictionary in parts:
				row.up = block.id
			for key: Vector2i in keys:
				under[key] = [block]
			for key: Vector2i in tiles:
				var beside: bool = false
				for way: Vector2i in [Vector2i.ZERO, Vector2i.LEFT, Vector2i.RIGHT, Vector2i.UP, Vector2i.DOWN]:
					beside = beside or keys.has(key + way)
				var reach: float = (tiles[key][0].box as AABB).get_center().distance_to((block.box as AABB).get_center()) + WorldView.NEAR_GROUND
				if beside and reach > WorldView.BLOCKS[level] - WorldView.BLOCK_SLACK:
					push_error("bake_ground: the block at %s has to start %.0f m out or more" % [block.box, reach + WorldView.BLOCK_SLACK])
					return false
	return true


## Where two flights meet in a bend, the lawn is cut in a round corner that neither of them fills. A stone landing does (0.9.0).
func _bends(steps: StairsMesh, stairs: Array) -> void:
	for i: int in stairs.size():
		for j: int in range(i + 1, stairs.size()):
			for one: Array in [["a", "b"], ["b", "a"]]:
				for two: Array in [["a", "b"], ["b", "a"]]:
					var s: Dictionary = stairs[i]
					var t: Dictionary = stairs[j]
					var at: Vector2 = Vector2(s[one[0]][0], s[one[0]][1])
					if at.distance_to(Vector2(t[two[0]][0], t[two[0]][1])) > 0.05:
						continue
					var a: Vector2 = (Vector2(s[one[1]][0], s[one[1]][1]) - at).normalized()
					var b: Vector2 = (Vector2(t[two[1]][0], t[two[1]][1]) - at).normalized()
					if a.dot(b) < -0.97:        # nearly straight on
						continue
					var from: Vector2 = a.orthogonal() * (-1.0 if a.orthogonal().dot(b) > 0.0 else 1.0)
					var to: Vector2 = b.orthogonal() * (-1.0 if b.orthogonal().dot(a) > 0.0 else 1.0)
					var far: float = maxf(s.width, t.width) * 0.5 + 0.14
					var y: float = minf(s["y" + one[0]], t["y" + two[0]]) - 0.015
					var mid: Vector3 = Vector3(at.x, y, at.y)
					var rim: Array[Vector3] = []
					for k: int in 9:
						var p: Vector2 = at + from.rotated(from.angle_to(to) * k / 8.0) * far
						rim.append(Vector3(p.x, y, p.y))
					steps._at(at, "steps")
					for k: int in 4:
						steps._quad(mid, rim[k * 2], rim[k * 2 + 1], rim[k * 2 + 2], Vector3.UP, StairsMesh.TREAD)
					for k: int in 8:
						var low: Vector3 = Vector3.DOWN * 0.35
						var way: Vector3 = (rim[k] + rim[k + 1]) * 0.5 - mid
						steps._quad(rim[k], rim[k + 1], rim[k + 1] + low, rim[k] + low, way, StairsMesh.TREAD)


## A stone rim round a building with walls of its own: from the edge of the cut lawn to its outline, as high as the ground.
func _rims(steps: StairsMesh) -> void:
	for row: Dictionary in _world.info.get("pits", []):
		var line: PackedVector2Array = PackedVector2Array()
		for q: Array in row.corners:
			line.append(Vector2(q[0], q[1]))
		var inner: PackedVector2Array = TerrainMesh.grown(line, -RIM_IN)
		var outer: PackedVector2Array = TerrainMesh.grown(line, TerrainMesh.PIT_GROW + RIM_OVER)
		for a: int in inner.size():
			# the corners of the two outlines, matched by nearness
			var b: int = (a + 1) % inner.size()
			var ends: Array[Vector2] = [_nearest(outer, inner[a]), _nearest(outer, inner[b])]
			var out: Vector2 = (ends[0] + ends[1] - inner[a] - inner[b]).normalized()
			var n: int = ceili(inner[a].distance_to(inner[b]) / RIM_STEP)
			for k: int in n:
				if _dug(ends[0].lerp(ends[1], (k + 0.5) / n)):        # the way in of a door that lies lower than the street
					continue
				var p: Array[Vector3] = []
				for t: float in [float(k) / n, float(k + 1) / n]:
					var o: Vector2 = ends[0].lerp(ends[1], t)
					var i: Vector2 = inner[a].lerp(inner[b], t)
					var y: float = _world.bare(o) + RIM_UP
					p.append(Vector3(i.x, y, i.y))
					p.append(Vector3(o.x, y, o.y))
				steps._at(ends[0].lerp(ends[1], (k + 0.5) / n), "walls")
				steps._quad(p[0], p[1], p[3], p[2], Vector3.UP, StairsMesh.STONE)
				var low: Vector3 = Vector3.DOWN * RIM_DEEP
				steps._quad(p[1], p[3], p[3] + low, p[1] + low, Vector3(out.x, 0.0, out.y), StairsMesh.STONE)


func _dug(p: Vector2) -> bool:
	for dig: Dictionary in _world.info.get("digs", []):
		var line: PackedVector2Array = PackedVector2Array()
		for q: Array in dig.corners:
			line.append(Vector2(q[0], q[1]))
		if World.within(p, line):
			return true
	return false


func _nearest(line: PackedVector2Array, p: Vector2) -> Vector2:
	var best: Vector2 = line[0]
	for q: Vector2 in line:
		if q.distance_squared_to(p) < best.distance_squared_to(p):
			best = q
	return best


func _mesh(kind: String, arrays: Array) -> void:
	if (arrays[Mesh.ARRAY_INDEX] as PackedInt32Array).is_empty():
		return
	var mesh: ArrayMesh = ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	_rows.append({"kind": kind, "mesh": mesh, "tris": (arrays[Mesh.ARRAY_INDEX] as PackedInt32Array).size() / 3})


func _json(path: String) -> Variant:
	var got: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if got == null:
		push_error("bake_ground: %s does not read" % path)
		return []
	return got


## Finds each lawn (grass cut off by walks, streets and walls of buildings) and gives it a mowing direction.
func _mowing(box: Vector4, step: int) -> Image:
	var nx: int = int(box.z - box.x) / step
	var nz: int = int(box.w - box.y) / step
	var si: Dictionary = _world.info.surface
	var snx: int = si.nx
	var snz: int = si.nz
	var ox: int = int(box.x - float(_world.info.box[0]))
	var oz: int = int(box.y - float(_world.info.box[1]))
	var raw: PackedByteArray = FileAccess.get_file_as_bytes(DATA + str(si.file)).decompress(snx * snz, FileAccess.COMPRESSION_DEFLATE)
	var label: PackedInt32Array = PackedInt32Array()
	label.resize(nx * nz)
	var up: PackedInt32Array = PackedInt32Array([0])
	for j: int in nz:
		var from: int = mini(oz + j * step + step / 2, snz - 1) * snx + ox + step / 2
		var at: int = j * nx
		var left: int = 0
		for i: int in nx:
			if ox + i * step >= snx or raw[from + i * step] != 0:
				left = 0
				continue
			var over: int = label[at + i - nx] if j > 0 else 0
			if left == 0:
				left = over
				if left == 0:
					left = up.size()
					up.append(left)
			elif over != 0 and over != left:
				var a: int = left
				while up[a] != a:
					a = up[a]
				var b: int = over
				while up[b] != b:
					b = up[b]
				up[maxi(a, b)] = mini(a, b)
			label[at + i] = left
	var way: PackedByteArray = PackedByteArray()
	way.resize(up.size())
	for k: int in range(1, up.size()):
		up[k] = up[up[k]]
		way[k] = hash(Vector2i(up[k], step)) % 8
	var out: PackedByteArray = PackedByteArray()
	out.resize(nx * nz)
	for k: int in nx * nz:
		var l: int = label[k]
		if l == 0:
			# a cell on a walk: take the lawn beside it, for the slivers of grass inside the cell
			if k >= nx and label[k - nx] != 0:
				l = label[k - nx]
			elif k + nx < nx * nz and label[k + nx] != 0:
				l = label[k + nx]
			elif k > 0 and label[k - 1] != 0:
				l = label[k - 1]
			elif k + 1 < nx * nz:
				l = label[k + 1]
		out[k] = way[l]
	return Image.create_from_data(nx, nz, false, Image.FORMAT_R8, out)


## Meters to the left or right of the nearest big street, its half width when it is a main one, and whether it has a painted middle.
func _streets(box: Vector4) -> Image:
	var nx: int = int((box.z - box.x) / STREET_STEP)
	var nz: int = int((box.w - box.y) / STREET_STEP)
	var out: PackedByteArray = PackedByteArray()
	out.resize(nx * nz * 3)
	var under: Array[Rect2] = []         # no yellow on the road below a bridge
	var along_bridge: Array[Transform2D] = []
	for d: Dictionary in _json(DATA + "decks.json"):
		if d.has("road"):
			var a: Vector2 = Vector2(d.line[0][0], d.line[0][1])
			var b: Vector2 = Vector2(d.line[-1][0], d.line[-1][1])
			along_bridge.append(Transform2D((b - a).angle(), a).affine_inverse())
			under.append(Rect2(5.0, -float(d.width) * 0.5 - 4.0, a.distance_to(b) - 10.0, float(d.width) + 8.0))
	var best: PackedFloat32Array = PackedFloat32Array()
	best.resize(nx * nz)
	best.fill(STREET_REACH)
	for street: Dictionary in (_json("res://data/streets.json") as Dictionary).streets:
		var main: bool = street.kind == "main"
		var line: Array = street.line
		for i: int in line.size() - 1:
			var a: Vector2 = Vector2(line[i][0], line[i][1])
			var b: Vector2 = Vector2(line[i + 1][0], line[i + 1][1])
			var size: float = a.distance_to(b)
			if size < 0.05:
				continue
			var dir: Vector2 = (b - a) / size
			# offsets keep one sign on a street however its line was drawn
			var side: Vector2 = Vector2(dir.y, -dir.x)
			if side.x < 0.0 or (side.x == 0.0 and side.y < 0.0):
				side = -side
			var r: Rect2 = Rect2(a, Vector2.ZERO).expand(b).grow(STREET_REACH)
			for j: int in range(maxi(0, floori((r.position.y - box.y) / STREET_STEP)), mini(nz - 1, floori((r.end.y - box.y) / STREET_STEP)) + 1):
				for k: int in range(maxi(0, floori((r.position.x - box.x) / STREET_STEP)), mini(nx - 1, floori((r.end.x - box.x) / STREET_STEP)) + 1):
					var p: Vector2 = Vector2(box.x + (k + 0.5) * STREET_STEP, box.y + (j + 0.5) * STREET_STEP) - a
					var along: float = p.dot(dir)
					if along < -4.0 or along > size + 4.0:
						continue
					var off: float = p.dot(side)
					var far: float = absf(off) + maxf(0.0, maxf(-along, along - size)) + (0.0 if main else 3.0)
					var at: int = j * nx + k
					if far < best[at]:
						best[at] = far
						out[at * 3] = clampi(roundi(off / 32.0 * 255.0) + 128, 0, 255)
						out[at * 3 + 1] = roundi(float(street.width) * 0.5 / 16.0 * 255.0)
						out[at * 3 + 2] = 255 if main else 85 if street.kind == "oneway" else 170
	for i: int in under.size():
		var spot: Vector2 = along_bridge[i].affine_inverse() * under[i].get_center()
		var mj: int = int((spot.y - box.y) / STREET_STEP)
		var mk: int = int((spot.x - box.x) / STREET_STEP)
		for j: int in range(mj - 20, mj + 21):
			for k: int in range(mk - 20, mk + 21):
				if under[i].has_point(along_bridge[i] * Vector2(box.x + (k + 0.5) * STREET_STEP, box.y + (j + 0.5) * STREET_STEP)):
					out[(j * nx + k) * 3 + 1] = 0
					out[(j * nx + k) * 3 + 2] = 0
	return Image.create_from_data(nx, nz, false, Image.FORMAT_RGB8, out)


## Steps and walls inside a building's shadow take its tone. Leafy shade is left out: a step is one flat tone.
func _shade_at(p: Vector2) -> Color:
	for h: Dictionary in _homes:
		if (h.box as Rect2).has_point(p):
			for k: int in 9:
				if Geometry2D.is_point_in_polygon(p - Vector2.ONE * float(h.slide) * k / 8.0, h.shape):
					return WorldView.COLORS.shade
	return Color.WHITE


## The outline of every building and how far its shadow falls, as in bake_world.py.
func _read_homes() -> void:
	for row: Dictionary in _json(DATA + "buildings.json"):
		var shape: PackedVector2Array = PackedVector2Array()
		for q: Array in row.shape:
			shape.append(Vector2(q[0], q[1]))
		var slide: float = minf(8.0, float(row.height) * 0.42) * sqrt(0.5)
		var box: Rect2 = Rect2(shape[0], Vector2.ZERO)
		for q: Vector2 in shape:
			box = box.expand(q).expand(q + Vector2.ONE * slide)
		_homes.append({"shape": shape, "slide": slide, "box": box})
