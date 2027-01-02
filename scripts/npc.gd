class_name Npc extends Node3D
## Stand-in figure with a name plate. Character models are not decoded yet.
var info: Dictionary
## How a name over a head looks. Layer 2, so a camera that is only looking at somebody can leave names out.
static func plate(l: Label3D, high: float, far := 0.0, c := Color.WHITE) -> Label3D:
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED; l.font_size = 40; l.pixel_size = 0.006; l.outline_size = 12; l.position.y = high; l.visibility_range_end = far; l.modulate = c; l.layers = 2; return l
static func figure(color: Color, title: String, sub := "") -> Node3D:
	var r := Node3D.new(); var m := MeshInstance3D.new(); var c := CapsuleMesh.new(); c.radius = 0.3; c.height = 1.45; m.mesh = c; m.position.y = 0.73
	var h := MeshInstance3D.new(); var s := SphereMesh.new(); s.radius = 0.17; s.height = 0.36; h.mesh = s; h.position.y = 1.62
	var a := StandardMaterial3D.new(); a.albedo_color = color; a.roughness = 0.9; m.material_override = a; var b := StandardMaterial3D.new(); b.albedo_color = Color("c99a78"); h.material_override = b
	r.add_child(m); r.add_child(h); var l := Label3D.new(); l.text = title + ("\n" + sub if sub else ""); r.add_child(plate(l, 2.2, 35)); return r
func setup(d: Dictionary) -> void:
	info = d; position = Vector3(d.pos[0], d.pos[1], d.pos[2]); add_child(figure(Color.from_hsv(float(hash(d.name) % 100) / 100.0, 0.45, 0.5), d.name, d.role))
func settle() -> void:
	var q := PhysicsRayQueryParameters3D.create(global_position + Vector3.UP * 1.6, global_position + Vector3.DOWN * 6); q.collision_mask = 1
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	if hit: global_position = hit.position
