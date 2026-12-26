extends SceneTree
## Makes the building meshes the game loads. Run it after bake_world.py and after any change to
## building_view.gd, building_mesh.gd or to which halls the landmarks draw themselves:
##   godot --headless --path . -s res://tools/map/bake_buildings.gd
## Out: data/world/mesh_buildings/buildings.res (a MeshLibrary) and index.json.

const View := preload("res://scripts/view/building_view.gd")
const World := preload("res://scripts/sim/world.gd")
const LANDMARKS := "res://scripts/view/landmarks.gd"
const DOWNTOWN: Array[String] = ["res://scripts/view/downtown/shops.gd", "res://scripts/view/downtown/heroes.gd", "res://scripts/view/downtown/old_houses.gd",
	"res://scripts/view/downtown/library.gd", "res://scripts/view/downtown/garage2_view.gd"]


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var t: int = Time.get_ticks_msec()
	var world: RefCounted = World.new()
	if not world.load_world():
		_stop("the world does not load: " + world.error)
		return
	var marks: Node3D = (load(LANDMARKS) as GDScript).new()
	root.add_child(marks)
	marks.call("build", world)
	var alone: PackedStringArray = marks.call("replaces")
	if not (marks.get("missing") as PackedStringArray).is_empty():
		_stop("landmarks that do not load: " + ", ".join(marks.get("missing")))
		return
	# the houses of Greek Row are drawn by greek_view.gd
	for h: Dictionary in JSON.parse_string(FileAccess.get_file_as_string("res://tools/map/west.json")).houses:
		alone.append(h.id)
	# and downtown by its own views. Run bake_shops.gd first: the shops know their buildings from it
	for name_: String in DOWNTOWN:
		if ResourceLoader.exists(name_):
			var town: Node3D = (load(name_) as GDScript).new()
			root.add_child(town)
			if name_.ends_with("heroes.gd") or name_.ends_with("shops.gd"):       # these two learn their ids while they build
				town.call("build", world)
			for id: String in town.call("replaces"):
				if not alone.has(id):
					alone.append(id)
			town.queue_free()
	var view: Node3D = View.new()
	var rows: Array = view.make(world, alone)
	if rows.is_empty():
		_stop("no buildings")
		return
	var lib := MeshLibrary.new()
	var chunks: Array = []
	var sum: Array[int] = [0, 0]
	for r: Array in rows:
		var row: Array = [r[0], -1, -1]
		for k: int in 2:
			var mesh: ArrayMesh = r[k + 1]
			if mesh == null:
				continue
			var id: int = lib.get_last_unused_item_id()
			lib.create_item(id)
			lib.set_item_name(id, "%s_%s" % [r[0], ["near", "far"][k]])
			lib.set_item_mesh(id, mesh)
			row[k + 1] = id
			sum[k] += mesh.surface_get_array_index_len(0) / 3
		chunks.append(row)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(View.BAKED))
	var err: int = ResourceSaver.save(lib, View.BAKED + View.MESHES, ResourceSaver.FLAG_COMPRESS)
	if err != OK:
		_stop("buildings.res does not save: " + error_string(err))
		return
	var doors: Dictionary = {}
	for id: String in view.doors:
		var d: Array = view.doors[id]
		doors[id] = [snappedf(d[0].x, 0.01), snappedf(d[0].y, 0.01), snappedf(d[0].z, 0.01), snappedf(d[1].x, 0.001), snappedf(d[1].y, 0.001)]
	var file := FileAccess.open(View.BAKED + View.INDEX, FileAccess.WRITE)
	file.store_string(JSON.stringify({"v": 1, "source": View.source_mark(), "alone": Array(alone), "tris": sum[0] + sum[1], "chunks": chunks, "doors": doors}))
	file.close()
	print("chunks %d  near %d  far %d triangles  %.1f MB  %d ms" % [rows.size(), sum[0], sum[1], FileAccess.open(View.BAKED + View.MESHES, FileAccess.READ).get_length() / 1048576.0, Time.get_ticks_msec() - t])
	print("BUILDINGS bake ok")
	view.free()
	marks.free()
	quit(0)


func _stop(why: String) -> void:
	print("BUILDINGS bake failed: ", why)
	quit(1)
