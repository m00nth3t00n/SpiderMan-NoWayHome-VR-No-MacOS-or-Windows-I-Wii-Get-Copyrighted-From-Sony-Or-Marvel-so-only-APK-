from ursina import *
import random
import math

try:
    import openvr
    OPENVR_AVAILABLE = True
except ImportError:
    OPENVR_AVAILABLE = False

app = Ursina()

# ==========================================
# 1. OPENVR INITIALIZATION (QUEST 2 / 3 / 3S)
# ==========================================
vr_enabled = False
vr_system = None
if OPENVR_AVAILABLE:
    try:
        vr_system = openvr.init(openvr.VRApplication_Scene)
        vr_enabled = True
    except Exception as e:
        print("SteamVR not detected, starting in Desktop Mouse & Keyboard Mode:", e)

controller_indices = {'left': None, 'right': None}
haptic_levels = [("HIGH", 1.0), ("LOW", 0.4), ("OFF", 0.0)]
current_haptic_idx = 0

def trigger_haptic(side, duration_microseconds=2500):
    scale = haptic_levels[current_haptic_idx][1]
    if not vr_enabled or scale <= 0.0:
        return
    if side == 'both':
        trigger_haptic('left', duration_microseconds)
        trigger_haptic('right', duration_microseconds)
        return
    idx = controller_indices.get(side)
    if idx is not None:
        scaled = int(duration_microseconds * scale)
        vr_system.triggerHapticPulse(idx, 0, min(scaled, 3999))

# ==========================================
# 2. SUIT SWITCHER (BASE: BLACK & RED SUIT)
# ==========================================
suits = [
    {
        "name": "BLACK & RED SUIT (BASE)",
        "hand_color": color.rgb(205, 22, 32),
        "cuff_color": color.rgb(22, 22, 26),
        "stripe_color": color.rgb(18, 18, 22),
        "web_color": color.white,
        "web_thickness": 3,
        "pull_boost": 34.0
    },
    {
        "name": "INTEGRATED SUIT",
        "hand_color": color.rgb(215, 28, 38),
        "cuff_color": color.gold,
        "stripe_color": color.gold,
        "web_color": color.white,
        "web_thickness": 3,
        "pull_boost": 38.0
    },
    {
        "name": "BLACK & GOLD SUIT",
        "hand_color": color.rgb(24, 24, 28),
        "cuff_color": color.gold,
        "stripe_color": color.gold,
        "web_color": color.yellow,
        "web_thickness": 4,
        "pull_boost": 44.0
    },
]
current_suit_idx = 0

# ==========================================
# 3. ARTICULATED 3D SPIDER-MAN VIRTUAL HANDS
# ==========================================
class VirtualSpiderHand(Entity):
    def __init__(self, side='right', **kwargs):
        super().__init__(**kwargs)
        self.side = side
        flip = -1 if side == 'left' else 1
        suit = suits[0]

        # Wrist & Mechanical Web-Shooter Cuff
        self.wrist = Entity(parent=self, model='cube', position=(0, 0, -0.05), scale=(0.068, 0.048, 0.07), color=suit["cuff_color"])
        self.shooter_nozzle = Entity(parent=self, model='cube', position=(0, -0.028, 0.01), scale=(0.032, 0.018, 0.045), color=color.dark_gray)
        self.web_tip = Entity(parent=self, position=(0, -0.025, 0.04))

        # Sculpted Glove Palm
        self.palm = Entity(parent=self, model='cube', position=(0, 0, 0.025), scale=(0.078, 0.036, 0.085), color=suit["hand_color"])

        # Spider-Man Glove Back Emblem & Web Striping
        self.emblem = Entity(parent=self, model='cube', position=(0, 0.019, 0.025), scale=(0.022, 0.003, 0.030), color=suit["stripe_color"])
        self.stripe1 = Entity(parent=self, model='cube', position=(0, 0.019, 0.005), scale=(0.079, 0.002, 0.004), color=suit["stripe_color"])
        self.stripe2 = Entity(parent=self, model='cube', position=(0, 0.019, 0.048), scale=(0.079, 0.002, 0.004), color=suit["stripe_color"])

        # 4 Articulated Fingers (Pivot at knuckle so they curl naturally)
        self.fingers = {}
        finger_specs = [
            ('index',  -0.028 * flip, 0.072),
            ('middle', -0.009 * flip, 0.080),
            ('ring',    0.010 * flip, 0.074),
            ('pinky',   0.028 * flip, 0.060),
        ]
        for fname, x_off, length in finger_specs:
            pivot = Entity(parent=self, position=(x_off, 0.004, 0.065))
            mesh = Entity(parent=pivot, model='cube', position=(0, 0, length / 2), scale=(0.015, 0.016, length), color=suit["hand_color"])
            band = Entity(parent=pivot, model='cube', position=(0, 0.0085, length * 0.45), scale=(0.016, 0.002, 0.004), color=suit["stripe_color"])
            self.fingers[fname] = (pivot, mesh, band)

        # Articulated Thumb
        self.thumb_pivot = Entity(parent=self, position=(-0.038 * flip, -0.004, 0.015), rotation=(0, -35 * flip, 0))
        self.thumb_mesh = Entity(parent=self.thumb_pivot, model='cube', position=(0, 0, 0.026), scale=(0.018, 0.018, 0.052), color=suit["hand_color"])

    def apply_suit(self, suit):
        self.wrist.color = suit["cuff_color"]
        self.palm.color = suit["hand_color"]
        self.emblem.color = suit["stripe_color"]
        self.stripe1.color = suit["stripe_color"]
        self.stripe2.color = suit["stripe_color"]
        self.thumb_mesh.color = suit["hand_color"]
        for pivot, mesh, band in self.fingers.values():
            mesh.color = suit["hand_color"]
            band.color = suit["stripe_color"]

    def set_pose(self, pose_name):
        if pose_name == 'thwip':
            targets = {'index': 5, 'middle': 105, 'ring': 105, 'pinky': 5}
            thumb_angle = 45
        elif pose_name == 'fist':
            targets = {'index': 95, 'middle': 105, 'ring': 105, 'pinky': 95}
            thumb_angle = 65
        else:
            targets = {'index': 15, 'middle': 20, 'ring': 22, 'pinky': 25}
            thumb_angle = 15

        for fname, angle in targets.items():
            pivot, _, _ = self.fingers[fname]
            pivot.rotation_x = lerp(pivot.rotation_x, angle, time.dt * 18)
        self.thumb_pivot.rotation_x = lerp(self.thumb_pivot.rotation_x, thumb_angle, time.dt * 18)

# ==========================================
# 4. PLAYER RIG, WEIGHT PHYSICS & RETICLES
# ==========================================
player_pos = Vec3(0, 1.7, -2.0)
player_vel = Vec3(0, 0, 0)
gravity = -24.0
player_mass = 76.0
grounded = True
game_mode = "ROOM"
story_completed = False

rig = Entity(position=player_pos)
camera.parent = rig

left_hand = VirtualSpiderHand(side='left', parent=rig, position=(-0.22, -0.18, 0.42))
right_hand = VirtualSpiderHand(side='right', parent=rig, position=(0.22, -0.18, 0.42))

reticles = {
    'left': Entity(model='sphere', scale=0.12, color=color.cyan, enabled=False),
    'right': Entity(model='sphere', scale=0.12, color=color.cyan, enabled=False)
}

web_active = {'left': False, 'right': False}
grapple_point = {'left': Vec3(0, 0, 0), 'right': Vec3(0, 0, 0)}
rope_length = {'left': 0.0, 'right': 0.0}
web_lines = {
    'left': Entity(model=Mesh(vertices=[Vec3(0,0,0), Vec3(0,0,0)], mode='line', thickness=3), color=color.white, enabled=False),
    'right': Entity(model=Mesh(vertices=[Vec3(0,0,0), Vec3(0,0,0)], mode='line', thickness=3), color=color.white, enabled=False)
}

# ==========================================
# 5. PETER'S VINTAGE ROOM (STARTING HUB)
# ==========================================
room_root = Entity(position=(0, 0, 0))

Entity(parent=room_root, model='cube', position=(0, -0.1, 0), scale=(8, 0.2, 8), color=color.rgb(110, 72, 42), collider='box')
Entity(parent=room_root, model='cube', position=(0, 3.6, 0), scale=(8, 0.2, 8), color=color.rgb(210, 198, 175), collider='box')
Entity(parent=room_root, model='cube', position=(0, 1.8, 4.0), scale=(8, 3.6, 0.2), color=color.rgb(185, 165, 135), collider='box')
Entity(parent=room_root, model='cube', position=(0, 1.8, -4.0), scale=(8, 3.6, 0.2), color=color.rgb(185, 165, 135), collider='box')
Entity(parent=room_root, model='cube', position=(-4.0, 1.8, 0), scale=(0.2, 3.6, 8), color=color.rgb(175, 155, 125), collider='box')
Entity(parent=room_root, model='cube', position=(4.0, 1.8, 0), scale=(0.2, 3.6, 8), color=color.rgb(175, 155, 125), collider='box')

# Vintage Bed, Wooden Desk & Retro CRT TV
Entity(parent=room_root, model='cube', position=(-2.6, 0.35, 1.8), scale=(2.0, 0.7, 3.2), color=color.rgb(130, 35, 35), collider='box')
Entity(parent=room_root, model='cube', position=(2.5, 0.45, 2.2), scale=(2.2, 0.9, 1.1), color=color.rgb(95, 60, 32), collider='box')
Entity(parent=room_root, model='cube', position=(2.5, 1.15, 2.2), scale=(0.75, 0.6, 0.6), color=color.rgb(45, 45, 48), collider='box')

# Interactive Wall Posters
btn_story = Entity(parent=room_root, model='cube', position=(-1.8, 1.9, 3.85), scale=(1.5, 1.1, 0.1), color=color.rgb(40, 150, 75), collider='box')
Text(parent=btn_story, text="START STORY\n(THE TUTORIAL)\n[RECOMMENDED]", position=(0, 0, -0.6), origin=(0, 0), scale=4.5, color=color.white)

btn_freeplay = Entity(parent=room_root, model='cube', position=(0, 1.9, 3.85), scale=(1.5, 1.1, 0.1), color=color.rgb(45, 110, 185), collider='box')
Text(parent=btn_freeplay, text="FREE PLAY\n(Better after\nStory Mode)", position=(0, 0, -0.6), origin=(0, 0), scale=4.5, color=color.white)

btn_settings = Entity(parent=room_root, model='cube', position=(1.8, 1.9, 3.85), scale=(1.5, 1.1, 0.1), color=color.rgb(195, 115, 35), collider='box')
settings_label = Text(parent=btn_settings, text="SETTINGS\nHaptics: HIGH\n[Shoot to Toggle]", position=(0, 0, -0.6), origin=(0, 0), scale=4.2, color=color.white)

# ==========================================
# 6. NYC / TIMES SQUARE OUTDOOR WORLD
# ==========================================
city_root = Entity(enabled=False)
ground = Entity(parent=city_root, model='plane', scale=(400, 1, 400), color=color.rgb(220, 225, 235), collider='box')
sky = Sky(color=color.rgb(18, 22, 42))

for x in range(-120, 121, 35):
    for z in range(-120, 121, 35):
        if abs(x) < 20 and abs(z) < 20:
            continue
        h = random.randint(35, 95)
        b = Entity(
            parent=city_root,
            model='cube',
            position=(x, h / 2, z),
            scale=(18, h, 18),
            color=color.rgb(40, 48, 65),
            collider='box'
        )
        if random.random() > 0.55:
            Entity(
                parent=b,
                model='quad',
                position=(0, -0.2, -0.51),
                scale=(0.8, 0.25, 1),
                color=random.choice([color.red, color.cyan, color.orange])
            )

# ==========================================
# 7. STORY MODE & FREE PLAY SYSTEM
# ==========================================
current_story = 1
story_targets = []
story_score = 0
story_goal = 4
banner_timer = 0.0

hud_text = Text(
    parent=camera.ui,
    text='',
    position=(-0.82, 0.45),
    scale=1.05,
    color=color.white
)

notice_text = Text(
    parent=camera.ui,
    text='',
    position=(0, -0.32),
    origin=(0, 0),
    scale=1.15,
    color=color.yellow
)

def show_notice(msg, duration=5.0):
    global banner_timer
    notice_text.text = msg
    banner_timer = duration

def clear_story_targets():
    global story_targets
    for t in story_targets:
        destroy(t)
    story_targets.clear()

def enter_peters_room():
    global game_mode, player_pos, player_vel
    game_mode = "ROOM"
    clear_story_targets()
    room_root.enabled = True
    city_root.enabled = False
    player_pos = Vec3(0, 1.7, -2.0)
    player_vel = Vec3(0, 0, 0)
    for side in ['left', 'right']:
        release_web(side)
        reticles[side].scale = 0.12
    trigger_haptic('both', 2000)
    show_notice("PETER'S VINTAGE ROOM: Shoot a wall poster with your web to begin!", 6.0)

def start_free_play():
    global game_mode, player_pos, player_vel
    game_mode = "FREEPLAY"
    clear_story_targets()
    room_root.enabled = False
    city_root.enabled = True
    player_pos = Vec3(0, 28, 0)
    player_vel = Vec3(0, 0, 0)
    for side in ['left', 'right']:
        reticles[side].scale = 0.35
    trigger_haptic('both', 3000)
    if not story_completed:
        show_notice("FREE PLAY ACTIVE — Tip: It's better to finish Story Mode first to master all 3 chapters!", 7.0)
    else:
        show_notice("FREE PLAY ACTIVE — Enjoy swinging across snowy New York!", 4.0)

def start_story(chapter):
    global game_mode, current_story, story_score, story_goal, player_pos, player_vel
    game_mode = "STORY"
    room_root.enabled = False
    city_root.enabled = True
    current_story = chapter
    story_score = 0
    player_vel = Vec3(0, 0, 0)
    clear_story_targets()
    for side in ['left', 'right']:
        reticles[side].scale = 0.35
    trigger_haptic('both', 3000)

    if chapter == 1:
        story_goal = 4
        player_pos = Vec3(0, 5, 0)
        positions = [Vec3(0, 12, 25), Vec3(18, 18, 35), Vec3(-18, 22, 40), Vec3(0, 28, 55)]
        for pos in positions:
            drone = Entity(model='sphere', scale=2.2, position=pos, color=color.cyan, collider='sphere')
            story_targets.append(drone)

    elif chapter == 2:
        story_goal = 5
        player_pos = Vec3(0, 18, -20)
        for i in range(5):
            car = Entity(
                model='cube',
                scale=(3.2, 2.0, 5.5),
                position=(random.choice([-6, 0, 6]), 1.2, i * 28),
                color=color.orange,
                collider='box'
            )
            car.speed = random.uniform(14.0, 22.0)
            story_targets.append(car)

    elif chapter == 3:
        story_goal = 4
        player_pos = Vec3(0, 38, 0)
        rift_positions = [Vec3(35, 55, 35), Vec3(-40, 65, 30), Vec3(35, 70, -40), Vec3(-35, 60, -35)]
        for pos in rift_positions:
            rift = Entity(model='torus', scale=5.0, position=pos, color=color.magenta, collider='sphere')
            story_targets.append(rift)

# ==========================================
# 8. MECHANICS: SUIT SWITCH, AIMING & WEIGHTED SWING
# ==========================================
def switch_suit():
    global current_suit_idx
    current_suit_idx = (current_suit_idx + 1) % len(suits)
    suit = suits[current_suit_idx]
    left_hand.apply_suit(suit)
    right_hand.apply_suit(suit)
    for side in ['left', 'right']:
        web_lines[side].color = suit["web_color"]
        web_lines[side].model.thickness = suit["web_thickness"]
        web_lines[side].model.generate()
    trigger_haptic('both', 3500)

def get_hand_aim(hand):
    origin = hand.web_tip.world_position
    max_dist = 12 if game_mode == "ROOM" else 110
    return raycast(origin, hand.forward, distance=max_dist, ignore=[rig, left_hand, right_hand])

def shoot_web(side, hand):
    global story_score, current_haptic_idx, story_completed
    hit = get_hand_aim(hand)
    if hit.hit:
        trigger_haptic(side, 2800)

        if game_mode == "ROOM":
            if hit.entity == btn_story:
                start_story(1)
                return
            elif hit.entity == btn_freeplay:
                start_free_play()
                return
            elif hit.entity == btn_settings:
                current_haptic_idx = (current_haptic_idx + 1) % len(haptic_levels)
                lvl_name = haptic_levels[current_haptic_idx][0]
                settings_label.text = f"SETTINGS\nHaptics: {lvl_name}\n[Shoot to Toggle]"
                trigger_haptic(side, 3000)
                return

        if game_mode == "STORY" and hit.entity in story_targets:
            trigger_haptic(side, 3999)
            story_targets.remove(hit.entity)
            destroy(hit.entity)
            story_score += 1
            if story_score >= story_goal:
                if current_story < 3:
                    start_story(current_story + 1)
                else:
                    story_completed = True
                    show_notice("STORY MODE COMPLETE! Returning to Peter's Room...", 5.0)
                    enter_peters_room()
            return

        if game_mode != "ROOM":
            web_active[side] = True
            grapple_point[side] = hit.world_point
            rope_length[side] = distance(player_pos, hit.world_point) * 0.92
            web_lines[side].enabled = True

def release_web(side):
    web_active[side] = False
    web_lines[side].enabled = False
    trigger_haptic(side, 800)

def super_jump():
    global player_vel, grounded
    if game_mode != "ROOM" and (grounded or player_pos.y < 3.0):
        player_vel.y = 25.0
        grounded = False
        trigger_haptic('both', 2200)

def convert_steamvr_matrix(mat):
    pos = Vec3(mat[0][3], mat[1][3], -mat[2][3])
    rot = Vec3(
        math.degrees(math.asin(-mat[1][2])),
        math.degrees(math.atan2(mat[0][2], mat[2][2])),
        math.degrees(math.atan2(mat[1][0], mat[1][1]))
    )
    return pos, rot

# Desktop Mouse & Keyboard Support
mouse_look_yaw = 0.0
mouse_look_pitch = 0.0

def input(key):
    if not vr_enabled:
        if key == 'left mouse down':
            shoot_web('left', left_hand)
        elif key == 'left mouse up':
            release_web('left')
        elif key == 'right mouse down':
            shoot_web('right', right_hand)
        elif key == 'right mouse up':
            release_web('right')
        elif key == 'space':
            super_jump()
        elif key == 'tab':
            switch_suit()

enter_peters_room()

# ==========================================
# 9. MAIN VR & DESKTOP GAME LOOP
# ==========================================
b_button_cooldown = 0.0
a_button_cooldown = 0.0
prev_aim_hit = {'left': False, 'right': False}

def update():
    global player_pos, player_vel, grounded, b_button_cooldown, a_button_cooldown, banner_timer
    global mouse_look_yaw, mouse_look_pitch
    dt = min(time.dt, 0.05)
    b_button_cooldown = max(0, b_button_cooldown - dt)
    a_button_cooldown = max(0, a_button_cooldown - dt)

    if banner_timer > 0:
        banner_timer -= dt
        if banner_timer <= 0:
            notice_text.text = ""

    if held_keys['0']: enter_peters_room()
    if held_keys['1']: start_story(1)
    if held_keys['2']: start_story(2)
    if held_keys['3']: start_story(3)
    if held_keys['f']: start_free_play()

    reeling_in = {'left': False, 'right': False}

    if vr_enabled:
        poses = vr_system.getDeviceToAbsoluteTrackingPose(
            openvr.TrackingUniverseStanding, 0, openvr.k_unMaxTrackedDeviceCount
        )
        for i in range(openvr.k_unMaxTrackedDeviceCount):
            if poses[i].bPoseIsValid:
                dev_class = vr_system.getTrackedDeviceClass(i)
                pos, rot = convert_steamvr_matrix(poses[i].mDeviceToAbsoluteTracking)
                if dev_class == openvr.TrackedDeviceClass_HMD:
                    camera.position = pos
                    camera.rotation = rot
                elif dev_class == openvr.TrackedDeviceClass_Controller:
                    role = vr_system.getControllerRoleForTrackedDeviceIndex(i)
                    result, state = vr_system.getControllerState(i)

                    trigger = state.rAxis[1].x > 0.7
                    grip = (state.ulButtonPressed & (1 << openvr.k_EButton_Grip)) != 0
                    btn_a = (state.ulButtonPressed & (1 << openvr.k_EButton_A)) != 0
                    btn_b = (state.ulButtonPressed & (1 << openvr.k_EButton_ApplicationMenu)) != 0

                    if btn_a and a_button_cooldown == 0:
                        super_jump()
                        a_button_cooldown = 0.4

                    if btn_b and b_button_cooldown == 0:
                        switch_suit()
                        b_button_cooldown = 0.4

                    if role == openvr.TrackedControllerRole_LeftHand:
                        controller_indices['left'] = i
                        left_hand.position = pos
                        left_hand.rotation = rot
                        reeling_in['left'] = grip
                        if trigger and not web_active['left']: shoot_web('left', left_hand)
                        elif not trigger and web_active['left']: release_web('left')

                    elif role == openvr.TrackedControllerRole_RightHand:
                        controller_indices['right'] = i
                        right_hand.position = pos
                        right_hand.rotation = rot
                        reeling_in['right'] = grip
                        if trigger and not web_active['right']: shoot_web('right', right_hand)
                        elif not trigger and web_active['right']: release_web('right')
    else:
        mouse_look_yaw += mouse.velocity[0] * 180
        mouse_look_pitch = clamp(mouse_look_pitch - mouse.velocity[1] * 180, -85, 85)
        camera.rotation = (mouse_look_pitch, mouse_look_yaw, 0)

        left_hand.rotation = camera.rotation
        right_hand.rotation = camera.rotation
        left_hand.position = camera.forward * 0.45 - camera.right * 0.22 - camera.up * 0.16
        right_hand.position = camera.forward * 0.45 + camera.right * 0.22 - camera.up * 0.16

        reeling_in['left'] = held_keys['shift']
        reeling_in['right'] = held_keys['shift']

        move_dir = (camera.forward * (held_keys['w'] - held_keys['s']) + camera.right * (held_keys['d'] - held_keys['a'])).normalized()
        if game_mode == "ROOM":
            player_pos += Vec3(move_dir.x, 0, move_dir.z) * 4.0 * dt
            player_pos.x = clamp(player_pos.x, -3.4, 3.4)
            player_pos.z = clamp(player_pos.z, -3.4, 3.4)
        else:
            player_vel += Vec3(move_dir.x, 0, move_dir.z) * 18.0 * dt

    # Update Articulated Virtual Hand Poses (Thwip, Fist, or Open)
    for side, hand in [('left', left_hand), ('right', right_hand)]:
        if reeling_in[side]:
            hand.set_pose('fist')
        elif web_active[side]:
            hand.set_pose('thwip')
        else:
            hand.set_pose('open')

    # Wrist Reticles
    for side, hand in [('left', left_hand), ('right', right_hand)]:
        aim_hit = get_hand_aim(hand)
        if aim_hit.hit and not web_active[side]:
            reticles[side].enabled = True
            reticles[side].position = aim_hit.world_point
            is_interactive = aim_hit.entity in (story_targets + [btn_story, btn_freeplay, btn_settings])
            reticles[side].color = color.lime if is_interactive else color.cyan
            if not prev_aim_hit[side]:
                trigger_haptic(side, 500)
            prev_aim_hit[side] = True
        else:
            reticles[side].enabled = False
            prev_aim_hit[side] = False

    # Outdoor Weighted Pendulum Physics & Story Animations
    if game_mode != "ROOM":
        if game_mode == "STORY" and current_story == 2:
            for car in story_targets:
                car.z += car.speed * dt
                if car.z > 140:
                    car.z = -140
        elif game_mode == "STORY" and current_story == 3:
            for rift in story_targets:
                rift.rotation_z += 90 * dt

        player_vel.y += gravity * dt
        pull_strength = suits[current_suit_idx]["pull_boost"]

        for side, hand in [('left', left_hand), ('right', right_hand)]:
            if web_active[side]:
                to_anchor = grapple_point[side] - player_pos
                dist = to_anchor.length()
                pull_dir = to_anchor.normalized()

                if reeling_in[side]:
                    rope_length[side] = max(3.0, rope_length[side] - 28.0 * dt)
                    player_vel += pull_dir * (pull_strength * 1.6) * dt
                    trigger_haptic(side, 1400)
                else:
                    if dist > rope_length[side]:
                        stretch = dist - rope_length[side]
                        radial_vel = player_vel.dot(pull_dir)
                        if radial_vel < 0:
                            player_vel -= pull_dir * radial_vel
                        player_vel += pull_dir * (stretch * (player_mass * 0.45)) * dt
                        forward_arc = Vec3(pull_dir.x, 0, pull_dir.z).normalized()
                        player_vel += forward_arc * (pull_strength * 0.42) * dt

                if player_vel.length() > 18.0:
                    trigger_haptic(side, 450)

                web_lines[side].model.vertices = [hand.web_tip.world_position, grapple_point[side]]
                web_lines[side].model.generate()

        player_vel *= (1.0 - (0.35 / player_mass))
        player_pos += player_vel * dt

        if player_pos.y <= 1.7:
            if not grounded and player_vel.y < -8.0:
                trigger_haptic('both', 2400)
            player_pos.y = 1.7
            grounded = True
            if player_vel.y < 0:
                player_vel.y = 0
        else:
            grounded = False

    rig.position = player_pos

    # Update HUD
    if game_mode == "ROOM":
        hud_text.text = (
            f"PETER'S VINTAGE ROOM  |  Suit: {suits[current_suit_idx]['name']}\n"
            f"Point & Shoot Web at a Wall Poster: [START STORY]  [FREE PLAY]  [SETTINGS]"
        )
    elif game_mode == "FREEPLAY":
        hud_text.text = (
            f"FREE PLAY MODE  |  Suit: {suits[current_suit_idx]['name']}\n"
            f"Press 0 for Peter's Room  |  Trigger/Click = Web  |  Grip/Shift = Zip  |  A/Space = Jump  |  B/Tab = Suit"
        )
    else:
        story_names = {
            1: "STORY 1: THE TUTORIAL (Web all 4 drones)",
            2: "STORY 2: THE TRAFFIC (Stop all 5 runaway vehicles)",
            3: "STORY 3: THE MULTIVERSE (Close all 4 sky portals)"
        }
        hud_text.text = (
            f"{story_names[current_story]}\n"
            f"Progress: {story_score} / {story_goal}   |   Suit: {suits[current_suit_idx]['name']}   |   0 = Room"
        )

app.run()
