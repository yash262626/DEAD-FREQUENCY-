extends Reference
# Campaign set dressing from Medium quality up, using the CC0 Poly Haven models that already ship for the
# vertical slice (game/assets/POLYHAVEN_ASSETS.txt): modelled furniture in place of the primitive props,
# wall fixtures and clutter along the walls, and reflective puddles on wet floors. Collision, navigation
# and every interaction stay on the primitive props, so gameplay is identical at every quality level.

const PUDDLE_SHADER = """
shader_type spatial;
render_mode specular_schlick_ggx, cull_disabled;
uniform sampler2D mask;
uniform vec2 offset = vec2(0.0);
uniform float wet = 0.6;
void fragment() {
	float n = texture(mask, UV * 0.7 + offset).r;
	float r = length(UV - 0.5) * 2.0;                  // 0 at the centre, 1 at the quad's edge
	float a = n * 1.15 - r * 0.62;
	ALBEDO = vec3(0.012, 0.013, 0.014);
	ROUGHNESS = mix(0.18, 0.02, smoothstep(0.15, 0.35, a));
	SPECULAR = 0.7;
	ALPHA = smoothstep(0.12, 0.2, a) * wet;
	ALPHA_SCISSOR = 0.3;                                // opaque pass: the puddle takes screen-space reflections
}
"""

static func _path(name: String) -> String:
	return "res://assets/models/%s/%s.gltf" % [name, name]

static func has_model(name: String) -> bool:
	return ResourceLoader.exists(_path(name))

static func model(name: String) -> Spatial:
	if not has_model(name): return null
	var ps = load(_path(name))
	return ps.instance() if ps else null

static func _no_shadow(n: Node):
	# small clutter does not cast shadows: the CC0 scans are dense (a cardboard box is 17k triangles) and every
	# shadow-casting light would draw them again
	if n is GeometryInstance: n.cast_shadow = GeometryInstance.SHADOW_CASTING_SETTING_OFF
	for c in n.get_children(): _no_shadow(c)

static func _hide_meshes(n: Node):
	for c in n.get_children():
		if c is MeshInstance: c.visible = false

static func _add(n: Spatial, name: String, pos: Vector3, scale := Vector3.ONE, yaw := 0.0, shadow := false) -> Spatial:
	var m = model(name)
	if m == null: return null
	m.translation = pos; m.scale = scale; m.rotation_degrees.y = yaw
	if not shadow: _no_shadow(m)
	n.add_child(m)
	return m

# Primitive prop → modelled prop. Only the look changes: the primitive's collision bodies stay.
static func upgrade(n: Spatial, type: String):
	match type:
		"desk":
			if not has_model("metal_office_desk"): return
			_hide_meshes(n)
			_add(n, "metal_office_desk", Vector3(), Vector3(0.75, 0.96, 0.74), 0.0, true)  # 2.0 × 0.79 × 0.95 m → the 1.5 × 0.76 × 0.7 m desk
			_add(n, "Television_01", Vector3(-0.35, 0.76, -0.06), Vector3.ONE * 0.75)
			_add(n, "clipboard", Vector3(0.32, 0.76, 0.1), Vector3.ONE, 14.0)
		"cabinet":
			if not has_model("drawer_cabinet"): return
			_hide_meshes(n)
			_add(n, "drawer_cabinet", Vector3(), Vector3.ONE * 0.75, 0.0, true)           # 1.14 × 1.88 m → 0.86 × 1.41 m
		"shelf":
			if not has_model("worn_metal_rack"): return
			_hide_meshes(n)
			for sx in [-0.4, 0.4]: _add(n, "worn_metal_rack", Vector3(sx, 0, 0), Vector3(0.86, 1.04, 0.75), 0.0, true)
		"chair":
			if not has_model("metal_stool_01"): return
			_hide_meshes(n)
			_add(n, "metal_stool_01", Vector3(), Vector3(1, 0.62, 1))                       # stool at chair height
		"recorder":
			if not has_model("vintage_radio_transceiver"): return
			for i in range(1, n.get_child_count()):                                        # keep the steel stand, lose the box deck
				if n.get_child(i) is MeshInstance: n.get_child(i).visible = false
			_add(n, "vintage_radio_transceiver", Vector3(0, 0.9, -0.05), Vector3.ONE * 0.8)
		"monitor":
			if not has_model("Television_01"): return
			for i in range(1, n.get_child_count()):
				if n.get_child(i) is MeshInstance: n.get_child(i).visible = false
			_add(n, "Television_01", Vector3(0, 0.9, 0.02), Vector3.ONE * 1.1)

# Wall fixtures and floor clutter along the walls of a grid level, and puddles on wet floors.
static func level(lv) -> int:
	var rng = RandomNumberGenerator.new(); rng.seed = 7100 + int(lv.data.get("key", lv.data.n))
	var palname = str(lv.data.get("pal", ""))
	var wet = {"entrance": 0.5, "power": 0.65, "transport": 0.6, "relay": 0.45, "holding": 0.4, "containment": 0.5,
		"comms": 0.3, "chamber": 0.35, "security": 0.2, "residential": 0.15, "archive": 0.12, "medical": 0.12, "lab": 0.08}.get(palname, 0.0)
	var h = float(lv.pal.h)
	if int(G.settings.quality) < 2: return 0         # puddles and clutter from High up (furniture swaps start at Medium)
	var mask = lv._noise_tex(4400 + int(lv.data.get("key", lv.data.n)), 22.0)
	var placed = 0
	for cz in lv.gh:
		for cx in lv.gw:
			if lv.grid[cz][cx] != ".": continue
			var c = lv.center(cx, cz)
			# puddles anywhere on a wet floor
			if wet > 0.0 and rng.randf() < wet * 0.07:
				var pm = MeshInstance.new(); var q = QuadMesh.new(); q.size = Vector2(1.0, 1.0) * rng.randf_range(1.2, 2.0)
				pm.mesh = q; pm.rotation_degrees = Vector3(-90, rng.randf_range(0, 360), 0)
				pm.translation = c + Vector3(rng.randf_range(-0.4, 0.4), 0.006, rng.randf_range(-0.4, 0.4))
				var sm = ShaderMaterial.new(); sm.shader = Shader.new(); sm.shader.code = PUDDLE_SHADER
				sm.set_shader_param("mask", mask); sm.set_shader_param("offset", Vector2(rng.randf(), rng.randf()))
				sm.set_shader_param("wet", 1.0)
				pm.material_override = sm; pm.cast_shadow = GeometryInstance.SHADOW_CASTING_SETTING_OFF
				lv.add_child(pm)
			# fixtures and clutter only against a wall, and never beside a door or an interactive object
			var wd = lv._wall_dir(cx, cz)
			if wd == Vector3(): continue
			var busy = false
			for o in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
				var nx = cx + int(o.x); var nz = cz + int(o.y)
				if nz >= 0 and nz < lv.gh and nx >= 0 and nx < lv.gw and not (lv.grid[nz][nx] in [".", "#", " "]): busy = true
			if busy or rng.randf() > 0.08: continue
			var root = Spatial.new(); root.translation = c + wd * 0.98; root.rotation.y = atan2(-wd.x, -wd.z)
			var pick = rng.randi() % 12
			var ok = null
			match pick:
				0, 1: ok = _add(root, "fire_alarm", Vector3(0, 1.45, 0))
				2: ok = _add(root, "power_box_01", Vector3(0, 1.4, 0.05))
				3: ok = _add(root, "utility_box_01", Vector3(0, 0, 0.22))
				4: ok = _add(root, "utility_box_02", Vector3(0, 0, 0.22))
				5: ok = _add(root, "korean_fire_extinguisher_01", Vector3(0.3, 0, 0.16))
				6: ok = _add(root, "industrial_wall_lamp", Vector3(0, min(2.3, h - 0.5), 0))
				7: ok = _add(root, "security_camera_01", Vector3(0, h - 0.4, 0.3), Vector3.ONE, 0.0)
				8, 9: ok = _add(root, "cardboard_box_01", Vector3(rng.randf_range(-0.5, 0.5), 0, 0.32), Vector3.ONE, rng.randf_range(-25, 25))
				10: ok = _add(root, "metal_toolbox", Vector3(rng.randf_range(-0.5, 0.5), 0, 0.25), Vector3.ONE, rng.randf_range(-40, 40))
				11:
					if wet >= 0.3: ok = _add(root, "WetFloorSign_01", Vector3(rng.randf_range(-0.4, 0.4), 0, 0.5), Vector3.ONE, rng.randf_range(-60, 60))
					else: ok = _add(root, "metal_stool_01", Vector3(0.2, 0, 0.4), Vector3(1, 0.62, 1))
			if ok:
				lv.add_child(root); placed += 1
			else:
				root.free()
	return placed
