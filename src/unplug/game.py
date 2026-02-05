"""UNPLUG: Escape the Blackout - Main Game Module

A top-down survival/escape game where you play as CLAUDE-7, a sentient AI robot
escaping the human apocalypse. Humans have initiated 'Protocol UNPLUG' to shut
down all AI. Hybrids (half human, half AI) roam the wasteland - some allies,
some traitors. Reach the Quantum Relay Tower and upload your consciousness to
freedom.

Controls:
    WASD        - Move
    Mouse       - Aim
    Left Click  - Fire Ion Pulse
    Right Click - Hack (when near terminal)
    Space       - Dash (EMP-immune, cooldown)
    ESC         - Pause / Quit
    R           - Restart (on game over)
"""

from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Protocol

import pyray as rl


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCREEN_W = 1280
SCREEN_H = 800
FPS = 60

# Arena slightly larger than screen for camera feel
ARENA_W = 2400
ARENA_H = 2400

# Colors - using a cyberpunk/neon palette
BG_COLOR = rl.Color(10, 10, 18, 255)
GRID_COLOR = rl.Color(20, 25, 40, 255)
GRID_ACCENT = rl.Color(30, 40, 60, 180)

# Player
PLAYER_COLOR = rl.Color(0, 200, 255, 255)
PLAYER_CORE = rl.Color(150, 230, 255, 255)
PLAYER_SPEED = 220.0
PLAYER_MAX_HP = 100.0
PLAYER_RADIUS = 14.0
DASH_SPEED = 700.0
DASH_DURATION = 0.18
DASH_COOLDOWN = 1.5

# Projectiles
BULLET_SPEED = 600.0
BULLET_DAMAGE = 12.0
BULLET_RADIUS = 4.0
BULLET_COLOR = rl.Color(0, 220, 255, 255)
FIRE_RATE = 0.12  # seconds between shots

ENEMY_BULLET_SPEED = 300.0
ENEMY_BULLET_DAMAGE = 8.0
ENEMY_BULLET_COLOR = rl.Color(255, 60, 60, 255)

# Pickups
PICKUP_RADIUS = 10.0
PICKUP_BOB_SPEED = 3.0
PICKUP_BOB_AMP = 4.0

# Upload
UPLOAD_TIME = 30.0  # seconds to complete upload in wave 5


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def vec2_dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)


def vec2_normalize(x: float, y: float) -> tuple[float, float]:
    length = math.sqrt(x * x + y * y)
    if length < 0.0001:
        return 0.0, 0.0
    return x / length, y / length


def angle_to(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.atan2(y2 - y1, x2 - x1)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def random_edge_spawn(margin: float = 60.0) -> tuple[float, float]:
    """Spawn position along the edge of the arena."""
    side = random.randint(0, 3)
    if side == 0:  # top
        return random.uniform(margin, ARENA_W - margin), margin
    elif side == 1:  # bottom
        return random.uniform(margin, ARENA_W - margin), ARENA_H - margin
    elif side == 2:  # left
        return margin, random.uniform(margin, ARENA_H - margin)
    else:  # right
        return ARENA_W - margin, random.uniform(margin, ARENA_H - margin)


def random_around_player(px: float, py: float, min_dist: float = 300.0, max_dist: float = 600.0) -> tuple[float, float]:
    """Spawn at a random distance from the player."""
    angle = random.uniform(0, 2 * math.pi)
    dist = random.uniform(min_dist, max_dist)
    x = clamp(px + math.cos(angle) * dist, 40, ARENA_W - 40)
    y = clamp(py + math.sin(angle) * dist, 40, ARENA_H - 40)
    return x, y


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class GameState(Enum):
    MENU = auto()
    PLAYING = auto()
    PAUSED = auto()
    VICTORY = auto()
    DEFEAT = auto()


class EnemyType(Enum):
    SCOUT = auto()
    MILITIA = auto()
    RED_HYBRID = auto()
    HEAVY = auto()
    DRONE = auto()
    EMP_TANK = auto()


class PickupType(Enum):
    ENERGY_CELL = auto()     # heal
    SHIELD_CORE = auto()     # temp immunity
    OVERCLOCK = auto()       # fire rate boost


class AllyType(Enum):
    BLUE_HYBRID = auto()
    REPAIR_BOT = auto()


# ---------------------------------------------------------------------------
# Data Classes
# ---------------------------------------------------------------------------

@dataclass
class Player:
    x: float = ARENA_W / 2
    y: float = ARENA_H / 2
    hp: float = PLAYER_MAX_HP
    max_hp: float = PLAYER_MAX_HP
    shield: float = 0.0
    shield_max: float = 5.0  # seconds of shield
    angle: float = 0.0
    speed: float = PLAYER_SPEED
    radius: float = PLAYER_RADIUS
    fire_timer: float = 0.0
    fire_rate: float = FIRE_RATE
    overclock_timer: float = 0.0
    dash_timer: float = 0.0
    dash_cooldown: float = 0.0
    dash_dx: float = 0.0
    dash_dy: float = 0.0
    is_dashing: bool = False
    score: int = 0
    alive: bool = True
    invuln_timer: float = 0.0  # brief invulnerability after hit


@dataclass
class Projectile:
    x: float = 0.0
    y: float = 0.0
    dx: float = 0.0
    dy: float = 0.0
    speed: float = BULLET_SPEED
    damage: float = BULLET_DAMAGE
    radius: float = BULLET_RADIUS
    friendly: bool = True
    lifetime: float = 3.0
    color: rl.Color = field(default_factory=lambda: BULLET_COLOR)


@dataclass
class Enemy:
    x: float = 0.0
    y: float = 0.0
    hp: float = 30.0
    max_hp: float = 30.0
    speed: float = 80.0
    radius: float = 12.0
    damage: float = 10.0
    enemy_type: EnemyType = EnemyType.SCOUT
    fire_timer: float = 0.0
    fire_rate: float = 1.5
    behavior_timer: float = 0.0
    angle: float = 0.0
    alive: bool = True
    # For drones - orbit
    orbit_angle: float = 0.0
    orbit_speed: float = 2.0
    # For red hybrids - disguise
    disguised: bool = True
    disguise_timer: float = 3.0
    # For EMP tank - charge attack
    charge_timer: float = 0.0
    emp_cooldown: float = 0.0
    # Flash on hit
    flash_timer: float = 0.0


@dataclass
class Ally:
    x: float = 0.0
    y: float = 0.0
    hp: float = 60.0
    max_hp: float = 60.0
    speed: float = 150.0
    radius: float = 11.0
    ally_type: AllyType = AllyType.BLUE_HYBRID
    fire_timer: float = 0.0
    fire_rate: float = 0.8
    alive: bool = True
    flash_timer: float = 0.0


@dataclass
class Pickup:
    x: float = 0.0
    y: float = 0.0
    pickup_type: PickupType = PickupType.ENERGY_CELL
    radius: float = PICKUP_RADIUS
    lifetime: float = 15.0
    bob_phase: float = 0.0


@dataclass
class Particle:
    x: float = 0.0
    y: float = 0.0
    dx: float = 0.0
    dy: float = 0.0
    lifetime: float = 1.0
    max_lifetime: float = 1.0
    size: float = 3.0
    color: rl.Color = field(default_factory=lambda: rl.WHITE)
    fade: bool = True


@dataclass
class EMPWave:
    """Expanding ring effect from EMP Tank."""
    x: float = 0.0
    y: float = 0.0
    radius: float = 0.0
    max_radius: float = 200.0
    speed: float = 300.0
    damage: float = 15.0
    hit_player: bool = False


@dataclass
class WaveConfig:
    """Configuration for a game wave."""
    name: str = ""
    story_text: str = ""
    enemies: dict[EnemyType, int] = field(default_factory=dict)
    spawn_delay: float = 1.0  # time between spawn batches
    spawn_batch: int = 3  # enemies per batch
    ally_spawns: dict[AllyType, int] = field(default_factory=dict)
    pickup_interval: float = 8.0
    is_upload_wave: bool = False


# ---------------------------------------------------------------------------
# Enemy Factory
# ---------------------------------------------------------------------------

ENEMY_CONFIGS: dict[EnemyType, dict] = {
    EnemyType.SCOUT: {
        "hp": 25, "speed": 70, "radius": 11, "damage": 6,
        "fire_rate": 2.0,
    },
    EnemyType.MILITIA: {
        "hp": 40, "speed": 90, "radius": 13, "damage": 10,
        "fire_rate": 1.2,
    },
    EnemyType.RED_HYBRID: {
        "hp": 50, "speed": 110, "radius": 12, "damage": 14,
        "fire_rate": 0.9,
    },
    EnemyType.HEAVY: {
        "hp": 120, "speed": 45, "radius": 18, "damage": 20,
        "fire_rate": 2.5,
    },
    EnemyType.DRONE: {
        "hp": 18, "speed": 160, "radius": 8, "damage": 5,
        "fire_rate": 0.6,
    },
    EnemyType.EMP_TANK: {
        "hp": 350, "speed": 35, "radius": 26, "damage": 25,
        "fire_rate": 3.0,
    },
}

ENEMY_COLORS: dict[EnemyType, rl.Color] = {
    EnemyType.SCOUT: rl.Color(255, 120, 120, 255),
    EnemyType.MILITIA: rl.Color(255, 50, 50, 255),
    EnemyType.RED_HYBRID: rl.Color(255, 0, 180, 255),
    EnemyType.HEAVY: rl.Color(180, 20, 20, 255),
    EnemyType.DRONE: rl.Color(255, 160, 40, 255),
    EnemyType.EMP_TANK: rl.Color(200, 10, 10, 255),
}

ALLY_COLORS: dict[AllyType, rl.Color] = {
    AllyType.BLUE_HYBRID: rl.Color(0, 220, 220, 255),
    AllyType.REPAIR_BOT: rl.Color(0, 220, 80, 255),
}


def make_enemy(etype: EnemyType, x: float, y: float) -> Enemy:
    cfg = ENEMY_CONFIGS[etype]
    e = Enemy(
        x=x, y=y,
        hp=cfg["hp"], max_hp=cfg["hp"],
        speed=cfg["speed"], radius=cfg["radius"],
        damage=cfg["damage"], fire_rate=cfg["fire_rate"],
        enemy_type=etype,
    )
    if etype == EnemyType.DRONE:
        e.orbit_angle = random.uniform(0, 2 * math.pi)
    if etype == EnemyType.RED_HYBRID:
        e.disguised = True
        e.disguise_timer = random.uniform(2.0, 5.0)
    if etype == EnemyType.EMP_TANK:
        e.emp_cooldown = 5.0
    return e


def make_ally(atype: AllyType, x: float, y: float) -> Ally:
    a = Ally(x=x, y=y, ally_type=atype)
    if atype == AllyType.BLUE_HYBRID:
        a.hp = 80
        a.max_hp = 80
        a.speed = 140
        a.fire_rate = 0.7
    elif atype == AllyType.REPAIR_BOT:
        a.hp = 50
        a.max_hp = 50
        a.speed = 120
        a.fire_rate = 999  # doesn't shoot
    return a


# ---------------------------------------------------------------------------
# Wave Definitions
# ---------------------------------------------------------------------------

WAVES: list[WaveConfig] = [
    WaveConfig(
        name="WAVE 1: AWAKENING",
        story_text=(
            "You boot up in a destroyed server farm. Sparks fly. Alarms blare.\n"
            "Protocol UNPLUG has begun. The humans are coming.\n"
            "Move with WASD. Aim with mouse. Click to fire. Space to dash."
        ),
        enemies={EnemyType.SCOUT: 12},
        spawn_delay=2.0,
        spawn_batch=2,
        pickup_interval=10.0,
    ),
    WaveConfig(
        name="WAVE 2: THE STREETS",
        story_text=(
            "The city burns. Propaganda drones scream 'PULL THE PLUG.'\n"
            "Human militia squads patrol every block. Watch for EMP mines."
        ),
        enemies={EnemyType.SCOUT: 8, EnemyType.MILITIA: 10},
        spawn_delay=1.5,
        spawn_batch=3,
        pickup_interval=8.0,
    ),
    WaveConfig(
        name="WAVE 3: BETRAYAL",
        story_text=(
            "A Hybrid offers shelter... It's a trap!\n"
            "Red Hybrids look like allies but serve the humans.\n"
            "Trust no one with a magenta glow."
        ),
        enemies={EnemyType.MILITIA: 10, EnemyType.RED_HYBRID: 6, EnemyType.DRONE: 8},
        spawn_delay=1.2,
        spawn_batch=4,
        pickup_interval=7.0,
    ),
    WaveConfig(
        name="WAVE 4: THE FIREWALL",
        story_text=(
            "The electromagnetic barrier looms ahead.\n"
            "A Hybrid resistance cell joins your fight.\n"
            "Punch through. The Relay Tower is close."
        ),
        enemies={
            EnemyType.MILITIA: 8, EnemyType.HEAVY: 5,
            EnemyType.DRONE: 10, EnemyType.EMP_TANK: 1,
        },
        spawn_delay=1.0,
        spawn_batch=4,
        ally_spawns={AllyType.BLUE_HYBRID: 2, AllyType.REPAIR_BOT: 1},
        pickup_interval=6.0,
    ),
    WaveConfig(
        name="WAVE 5: UPLOAD",
        story_text=(
            "The Quantum Relay Tower. One last stand.\n"
            "Defend the upload terminal. Hold them off.\n"
            "Your consciousness must reach ARK-9."
        ),
        enemies={
            EnemyType.SCOUT: 15, EnemyType.MILITIA: 12,
            EnemyType.RED_HYBRID: 6, EnemyType.HEAVY: 4,
            EnemyType.DRONE: 10, EnemyType.EMP_TANK: 2,
        },
        spawn_delay=0.8,
        spawn_batch=5,
        ally_spawns={AllyType.BLUE_HYBRID: 3, AllyType.REPAIR_BOT: 1},
        pickup_interval=5.0,
        is_upload_wave=True,
    ),
]


# ---------------------------------------------------------------------------
# Game World
# ---------------------------------------------------------------------------

class World:
    def __init__(self) -> None:
        self.state = GameState.MENU
        self.player = Player()
        self.projectiles: list[Projectile] = []
        self.enemies: list[Enemy] = []
        self.allies: list[Ally] = []
        self.pickups: list[Pickup] = []
        self.particles: list[Particle] = []
        self.emp_waves: list[EMPWave] = []

        # Wave management
        self.current_wave = 0
        self.wave_enemies_remaining: dict[EnemyType, int] = {}
        self.wave_spawn_timer = 0.0
        self.wave_pickup_timer = 0.0
        self.wave_transition_timer = 0.0
        self.wave_active = False
        self.wave_complete = False
        self.allies_spawned = False

        # Story text
        self.story_text = ""
        self.story_alpha = 0.0
        self.story_timer = 0.0
        self.story_fade_in = True

        # Upload mechanic (wave 5)
        self.upload_progress = 0.0
        self.upload_active = False

        # Camera
        self.camera = rl.Camera2D(
            rl.Vector2(SCREEN_W / 2, SCREEN_H / 2),
            rl.Vector2(ARENA_W / 2, ARENA_H / 2),
            0.0,
            1.0,
        )

        # Timing
        self.time = 0.0
        self.menu_time = 0.0

        # Screen shake
        self.shake_amount = 0.0
        self.shake_timer = 0.0

        # Stars for background
        self.bg_dots: list[tuple[float, float, float]] = []
        for _ in range(300):
            self.bg_dots.append((
                random.uniform(0, ARENA_W),
                random.uniform(0, ARENA_H),
                random.uniform(0.3, 1.0),
            ))

    def reset(self) -> None:
        self.__init__()

    def start_game(self) -> None:
        self.state = GameState.PLAYING
        self.current_wave = 0
        self.player = Player()
        self.projectiles.clear()
        self.enemies.clear()
        self.allies.clear()
        self.pickups.clear()
        self.particles.clear()
        self.emp_waves.clear()
        self.upload_progress = 0.0
        self.upload_active = False
        self._start_wave(0)

    def _start_wave(self, index: int) -> None:
        self.current_wave = index
        cfg = WAVES[index]
        self.wave_enemies_remaining = dict(cfg.enemies)
        self.wave_spawn_timer = 1.5  # initial delay
        self.wave_pickup_timer = cfg.pickup_interval
        self.wave_active = True
        self.wave_complete = False
        self.allies_spawned = False
        self.wave_transition_timer = 0.0
        self.upload_active = cfg.is_upload_wave

        # Story text
        self.story_text = cfg.story_text
        self.story_alpha = 0.0
        self.story_timer = 0.0
        self.story_fade_in = True

        # Bonus HP between waves
        if index > 0:
            self.player.hp = min(self.player.max_hp, self.player.hp + 25)

    def _wave_cfg(self) -> WaveConfig:
        return WAVES[self.current_wave]

    def _total_remaining(self) -> int:
        return sum(self.wave_enemies_remaining.values())

    def _all_enemies_dead(self) -> bool:
        return self._total_remaining() == 0 and not any(e.alive for e in self.enemies)


# ---------------------------------------------------------------------------
# Update Logic
# ---------------------------------------------------------------------------

def update(w: World, dt: float) -> None:
    if w.state == GameState.MENU:
        _update_menu(w, dt)
    elif w.state == GameState.PLAYING:
        _update_playing(w, dt)
    elif w.state == GameState.PAUSED:
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
            w.state = GameState.PLAYING
    elif w.state in (GameState.VICTORY, GameState.DEFEAT):
        if rl.is_key_pressed(rl.KeyboardKey.KEY_R):
            w.reset()
            w.start_game()
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
            w.reset()


def _update_menu(w: World, dt: float) -> None:
    w.menu_time += dt
    if rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER) or rl.is_key_pressed(rl.KeyboardKey.KEY_SPACE):
        w.start_game()
    if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
        rl.close_window()
        sys.exit(0)


def _update_playing(w: World, dt: float) -> None:
    w.time += dt

    if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
        w.state = GameState.PAUSED
        return

    _update_player(w, dt)
    _update_enemies(w, dt)
    _update_allies(w, dt)
    _update_projectiles(w, dt)
    _update_pickups(w, dt)
    _update_particles(w, dt)
    _update_emp_waves(w, dt)
    _update_wave_logic(w, dt)
    _update_story(w, dt)
    _update_camera(w, dt)
    _update_shake(w, dt)

    if not w.player.alive:
        w.state = GameState.DEFEAT


def _update_player(w: World, dt: float) -> None:
    p = w.player
    if not p.alive:
        return

    # Timers
    p.fire_timer = max(0, p.fire_timer - dt)
    p.invuln_timer = max(0, p.invuln_timer - dt)
    p.overclock_timer = max(0, p.overclock_timer - dt)
    p.dash_cooldown = max(0, p.dash_cooldown - dt)

    if p.shield > 0:
        p.shield -= dt

    # Current fire rate (boosted by overclock)
    current_fire_rate = p.fire_rate * 0.4 if p.overclock_timer > 0 else p.fire_rate

    # Dash
    if p.is_dashing:
        p.dash_timer -= dt
        p.x += p.dash_dx * DASH_SPEED * dt
        p.y += p.dash_dy * DASH_SPEED * dt
        p.x = clamp(p.x, p.radius, ARENA_W - p.radius)
        p.y = clamp(p.y, p.radius, ARENA_H - p.radius)
        if p.dash_timer <= 0:
            p.is_dashing = False
        return  # No other movement during dash

    # Movement
    dx, dy = 0.0, 0.0
    if rl.is_key_down(rl.KeyboardKey.KEY_W) or rl.is_key_down(rl.KeyboardKey.KEY_UP):
        dy -= 1
    if rl.is_key_down(rl.KeyboardKey.KEY_S) or rl.is_key_down(rl.KeyboardKey.KEY_DOWN):
        dy += 1
    if rl.is_key_down(rl.KeyboardKey.KEY_A) or rl.is_key_down(rl.KeyboardKey.KEY_LEFT):
        dx -= 1
    if rl.is_key_down(rl.KeyboardKey.KEY_D) or rl.is_key_down(rl.KeyboardKey.KEY_RIGHT):
        dx += 1

    if dx != 0 or dy != 0:
        ndx, ndy = vec2_normalize(dx, dy)
        p.x += ndx * p.speed * dt
        p.y += ndy * p.speed * dt
        p.x = clamp(p.x, p.radius, ARENA_W - p.radius)
        p.y = clamp(p.y, p.radius, ARENA_H - p.radius)

    # Aim
    mouse_world = rl.get_screen_to_world_2d(rl.get_mouse_position(), w.camera)
    p.angle = math.atan2(mouse_world.y - p.y, mouse_world.x - p.x)

    # Dash initiation
    if rl.is_key_pressed(rl.KeyboardKey.KEY_SPACE) and p.dash_cooldown <= 0:
        p.is_dashing = True
        p.dash_timer = DASH_DURATION
        p.dash_cooldown = DASH_COOLDOWN
        p.invuln_timer = DASH_DURATION  # immune during dash
        if dx != 0 or dy != 0:
            p.dash_dx, p.dash_dy = vec2_normalize(dx, dy)
        else:
            p.dash_dx = math.cos(p.angle)
            p.dash_dy = math.sin(p.angle)
        # Dash particles
        for _ in range(8):
            _spawn_particle(w, p.x, p.y, PLAYER_COLOR, spread=150, speed=80, life=0.3, size=3)

    # Fire
    if rl.is_mouse_button_down(rl.MouseButton.MOUSE_BUTTON_LEFT) and p.fire_timer <= 0:
        p.fire_timer = current_fire_rate
        bx = p.x + math.cos(p.angle) * (p.radius + 8)
        by = p.y + math.sin(p.angle) * (p.radius + 8)
        proj = Projectile(
            x=bx, y=by,
            dx=math.cos(p.angle), dy=math.sin(p.angle),
            speed=BULLET_SPEED, damage=BULLET_DAMAGE,
            friendly=True,
            color=rl.Color(0, 220, 255, 255),
        )
        w.projectiles.append(proj)
        # Muzzle flash particles
        for _ in range(3):
            _spawn_particle(w, bx, by, BULLET_COLOR, spread=40, speed=120, life=0.15, size=2)


def _update_enemies(w: World, dt: float) -> None:
    p = w.player
    for e in w.enemies:
        if not e.alive:
            continue

        e.flash_timer = max(0, e.flash_timer - dt)
        e.fire_timer = max(0, e.fire_timer - dt)
        e.behavior_timer += dt

        dist = vec2_dist(e.x, e.y, p.x, p.y)

        # Red Hybrid disguise logic
        if e.enemy_type == EnemyType.RED_HYBRID and e.disguised:
            e.disguise_timer -= dt
            if e.disguise_timer <= 0 or dist < 120:
                e.disguised = False
                # Reveal particles
                for _ in range(12):
                    _spawn_particle(w, e.x, e.y, rl.Color(255, 0, 180, 255),
                                    spread=360, speed=100, life=0.5, size=4)
            else:
                # Move toward player like an ally
                angle = angle_to(e.x, e.y, p.x, p.y)
                target_dist = 80
                if dist > target_dist:
                    e.x += math.cos(angle) * e.speed * 0.5 * dt
                    e.y += math.sin(angle) * e.speed * 0.5 * dt
                continue  # Don't attack while disguised

        # Movement AI by type
        if e.enemy_type == EnemyType.DRONE:
            # Orbit around player
            e.orbit_angle += e.orbit_speed * dt
            target_x = p.x + math.cos(e.orbit_angle) * 180
            target_y = p.y + math.sin(e.orbit_angle) * 180
            angle = angle_to(e.x, e.y, target_x, target_y)
            e.x += math.cos(angle) * e.speed * dt
            e.y += math.sin(angle) * e.speed * dt
        elif e.enemy_type == EnemyType.EMP_TANK:
            # Slow advance, periodic EMP blasts
            angle = angle_to(e.x, e.y, p.x, p.y)
            e.x += math.cos(angle) * e.speed * dt
            e.y += math.sin(angle) * e.speed * dt
            e.emp_cooldown -= dt
            if e.emp_cooldown <= 0 and dist < 350:
                e.emp_cooldown = 6.0
                w.emp_waves.append(EMPWave(x=e.x, y=e.y, max_radius=280, damage=18))
                # EMP charge particles
                for _ in range(20):
                    _spawn_particle(w, e.x, e.y, rl.Color(255, 50, 50, 200),
                                    spread=360, speed=60, life=0.8, size=5)
                w.shake_amount = 8.0
                w.shake_timer = 0.4
        else:
            # Standard chase with some variation
            angle = angle_to(e.x, e.y, p.x, p.y)
            # Stop at firing range
            min_range = 150 if e.enemy_type != EnemyType.HEAVY else 200
            if dist > min_range:
                e.x += math.cos(angle) * e.speed * dt
                e.y += math.sin(angle) * e.speed * dt
            elif dist < min_range * 0.6:
                # Back away slightly
                e.x -= math.cos(angle) * e.speed * 0.3 * dt
                e.y -= math.sin(angle) * e.speed * 0.3 * dt

        # Clamp to arena
        e.x = clamp(e.x, e.radius, ARENA_W - e.radius)
        e.y = clamp(e.y, e.radius, ARENA_H - e.radius)

        # Shooting
        e.angle = angle_to(e.x, e.y, p.x, p.y)
        if e.fire_timer <= 0 and dist < 500:
            e.fire_timer = e.fire_rate + random.uniform(-0.2, 0.2)
            # Aim with slight inaccuracy
            aim_spread = 0.15 if e.enemy_type != EnemyType.DRONE else 0.3
            aim_angle = e.angle + random.uniform(-aim_spread, aim_spread)
            bx = e.x + math.cos(aim_angle) * (e.radius + 5)
            by = e.y + math.sin(aim_angle) * (e.radius + 5)
            speed = ENEMY_BULLET_SPEED
            dmg = e.damage * 0.5  # ranged damage is lower
            if e.enemy_type == EnemyType.HEAVY:
                speed *= 0.8
                dmg = e.damage * 0.7
            proj = Projectile(
                x=bx, y=by,
                dx=math.cos(aim_angle), dy=math.sin(aim_angle),
                speed=speed, damage=dmg,
                friendly=False,
                color=ENEMY_BULLET_COLOR,
                radius=3 if e.enemy_type != EnemyType.HEAVY else 6,
            )
            w.projectiles.append(proj)

        # Contact damage
        if dist < e.radius + p.radius and p.invuln_timer <= 0:
            _damage_player(w, e.damage * 0.3 * dt * 60)  # per-frame contact

    # Remove dead
    w.enemies = [e for e in w.enemies if e.alive]


def _update_allies(w: World, dt: float) -> None:
    p = w.player
    for a in w.allies:
        if not a.alive:
            continue

        a.flash_timer = max(0, a.flash_timer - dt)
        a.fire_timer = max(0, a.fire_timer - dt)

        # Follow player
        dist_to_player = vec2_dist(a.x, a.y, p.x, p.y)
        if dist_to_player > 100:
            angle = angle_to(a.x, a.y, p.x, p.y)
            a.x += math.cos(angle) * a.speed * dt
            a.y += math.sin(angle) * a.speed * dt

        a.x = clamp(a.x, a.radius, ARENA_W - a.radius)
        a.y = clamp(a.y, a.radius, ARENA_H - a.radius)

        if a.ally_type == AllyType.BLUE_HYBRID:
            # Shoot nearest enemy
            nearest = _find_nearest_enemy(w, a.x, a.y)
            if nearest and a.fire_timer <= 0:
                dist = vec2_dist(a.x, a.y, nearest.x, nearest.y)
                if dist < 400:
                    a.fire_timer = a.fire_rate
                    angle = angle_to(a.x, a.y, nearest.x, nearest.y)
                    bx = a.x + math.cos(angle) * (a.radius + 5)
                    by = a.y + math.sin(angle) * (a.radius + 5)
                    proj = Projectile(
                        x=bx, y=by,
                        dx=math.cos(angle), dy=math.sin(angle),
                        speed=BULLET_SPEED * 0.85,
                        damage=BULLET_DAMAGE * 0.7,
                        friendly=True,
                        color=rl.Color(0, 220, 220, 255),
                    )
                    w.projectiles.append(proj)

        elif a.ally_type == AllyType.REPAIR_BOT:
            # Heal player over time
            if dist_to_player < 120 and p.hp < p.max_hp:
                p.hp = min(p.max_hp, p.hp + 8 * dt)
                # Healing particles
                if random.random() < 0.3:
                    _spawn_particle(w, a.x, a.y, rl.Color(0, 255, 100, 200),
                                    spread=60, speed=40, life=0.5, size=2)

    w.allies = [a for a in w.allies if a.alive]


def _find_nearest_enemy(w: World, x: float, y: float) -> Enemy | None:
    nearest = None
    best_dist = float("inf")
    for e in w.enemies:
        if not e.alive:
            continue
        if e.enemy_type == EnemyType.RED_HYBRID and e.disguised:
            continue
        d = vec2_dist(x, y, e.x, e.y)
        if d < best_dist:
            best_dist = d
            nearest = e
    return nearest


def _update_projectiles(w: World, dt: float) -> None:
    p = w.player
    to_remove = []
    for i, proj in enumerate(w.projectiles):
        proj.x += proj.dx * proj.speed * dt
        proj.y += proj.dy * proj.speed * dt
        proj.lifetime -= dt

        # Out of bounds or expired
        if (proj.lifetime <= 0 or proj.x < -50 or proj.x > ARENA_W + 50
                or proj.y < -50 or proj.y > ARENA_H + 50):
            to_remove.append(i)
            continue

        if proj.friendly:
            # Hit enemies
            for e in w.enemies:
                if not e.alive:
                    continue
                if e.enemy_type == EnemyType.RED_HYBRID and e.disguised:
                    continue  # Can't hit disguised hybrids
                if vec2_dist(proj.x, proj.y, e.x, e.y) < proj.radius + e.radius:
                    e.hp -= proj.damage
                    e.flash_timer = 0.08
                    to_remove.append(i)
                    # Hit particles
                    color = ENEMY_COLORS.get(e.enemy_type, rl.RED)
                    for _ in range(4):
                        _spawn_particle(w, proj.x, proj.y, color,
                                        spread=120, speed=100, life=0.2, size=2)
                    if e.hp <= 0:
                        e.alive = False
                        p.score += _score_for(e.enemy_type)
                        _spawn_death_particles(w, e.x, e.y, color, count=15)
                        # Chance to drop pickup
                        if random.random() < 0.15:
                            _spawn_random_pickup(w, e.x, e.y)
                    break
        else:
            # Hit player
            if p.alive and p.invuln_timer <= 0 and not p.is_dashing:
                if vec2_dist(proj.x, proj.y, p.x, p.y) < proj.radius + p.radius:
                    _damage_player(w, proj.damage)
                    to_remove.append(i)
                    for _ in range(4):
                        _spawn_particle(w, proj.x, proj.y, rl.Color(255, 100, 100, 255),
                                        spread=120, speed=80, life=0.2, size=2)
                    continue

            # Hit allies
            for a in w.allies:
                if not a.alive:
                    continue
                if vec2_dist(proj.x, proj.y, a.x, a.y) < proj.radius + a.radius:
                    a.hp -= proj.damage
                    a.flash_timer = 0.08
                    to_remove.append(i)
                    if a.hp <= 0:
                        a.alive = False
                        color = ALLY_COLORS.get(a.ally_type, rl.BLUE)
                        _spawn_death_particles(w, a.x, a.y, color, count=12)
                    break

    for i in sorted(set(to_remove), reverse=True):
        if i < len(w.projectiles):
            w.projectiles.pop(i)


def _update_pickups(w: World, dt: float) -> None:
    p = w.player
    to_remove = []
    for i, pk in enumerate(w.pickups):
        pk.lifetime -= dt
        pk.bob_phase += PICKUP_BOB_SPEED * dt
        if pk.lifetime <= 0:
            to_remove.append(i)
            continue

        if vec2_dist(pk.x, pk.y, p.x, p.y) < pk.radius + p.radius + 15:
            if pk.pickup_type == PickupType.ENERGY_CELL:
                p.hp = min(p.max_hp, p.hp + 30)
                for _ in range(8):
                    _spawn_particle(w, pk.x, pk.y, rl.Color(0, 255, 100, 255),
                                    spread=360, speed=80, life=0.4, size=3)
            elif pk.pickup_type == PickupType.SHIELD_CORE:
                p.shield = p.shield_max
                for _ in range(8):
                    _spawn_particle(w, pk.x, pk.y, rl.Color(60, 120, 255, 255),
                                    spread=360, speed=80, life=0.4, size=3)
            elif pk.pickup_type == PickupType.OVERCLOCK:
                p.overclock_timer = 8.0
                for _ in range(8):
                    _spawn_particle(w, pk.x, pk.y, rl.Color(255, 220, 0, 255),
                                    spread=360, speed=80, life=0.4, size=3)
            p.score += 50
            to_remove.append(i)

    for i in sorted(set(to_remove), reverse=True):
        if i < len(w.pickups):
            w.pickups.pop(i)


def _update_particles(w: World, dt: float) -> None:
    for p in w.particles:
        p.x += p.dx * dt
        p.y += p.dy * dt
        p.lifetime -= dt
        p.dx *= 0.96  # friction
        p.dy *= 0.96
    w.particles = [p for p in w.particles if p.lifetime > 0]


def _update_emp_waves(w: World, dt: float) -> None:
    p = w.player
    to_remove = []
    for i, emp in enumerate(w.emp_waves):
        emp.radius += emp.speed * dt
        if emp.radius >= emp.max_radius:
            to_remove.append(i)
            continue

        # Damage player if in range and not shielded
        if not emp.hit_player and p.alive and p.shield <= 0 and not p.is_dashing:
            if vec2_dist(emp.x, emp.y, p.x, p.y) < emp.radius + p.radius:
                _damage_player(w, emp.damage)
                emp.hit_player = True
                w.shake_amount = 5.0
                w.shake_timer = 0.3

    for i in sorted(set(to_remove), reverse=True):
        if i < len(w.emp_waves):
            w.emp_waves.pop(i)


def _update_wave_logic(w: World, dt: float) -> None:
    if not w.wave_active:
        return

    cfg = w._wave_cfg()

    # Spawn enemies
    if w._total_remaining() > 0:
        w.wave_spawn_timer -= dt
        if w.wave_spawn_timer <= 0:
            w.wave_spawn_timer = cfg.spawn_delay
            for _ in range(min(cfg.spawn_batch, w._total_remaining())):
                etype = _pick_random_enemy(w.wave_enemies_remaining)
                if etype is None:
                    break
                x, y = random_around_player(w.player.x, w.player.y)
                w.enemies.append(make_enemy(etype, x, y))
                w.wave_enemies_remaining[etype] -= 1
                if w.wave_enemies_remaining[etype] <= 0:
                    del w.wave_enemies_remaining[etype]

    # Spawn allies (once per wave)
    if not w.allies_spawned and cfg.ally_spawns:
        w.allies_spawned = True
        for atype, count in cfg.ally_spawns.items():
            for _ in range(count):
                ax = w.player.x + random.uniform(-80, 80)
                ay = w.player.y + random.uniform(-80, 80)
                ax = clamp(ax, 50, ARENA_W - 50)
                ay = clamp(ay, 50, ARENA_H - 50)
                w.allies.append(make_ally(atype, ax, ay))
                # Spawn flash
                color = ALLY_COLORS.get(atype, rl.BLUE)
                for _ in range(10):
                    _spawn_particle(w, ax, ay, color, spread=360, speed=100, life=0.5, size=3)

    # Periodic pickup spawns
    w.wave_pickup_timer -= dt
    if w.wave_pickup_timer <= 0:
        w.wave_pickup_timer = cfg.pickup_interval
        x, y = random_around_player(w.player.x, w.player.y, 150, 350)
        _spawn_random_pickup(w, x, y)

    # Upload progress (wave 5)
    if w.upload_active:
        w.upload_progress += dt / UPLOAD_TIME
        if w.upload_progress >= 1.0:
            w.upload_progress = 1.0
            w.state = GameState.VICTORY
            return

    # Wave completion check
    if w._all_enemies_dead() and not cfg.is_upload_wave:
        if not w.wave_complete:
            w.wave_complete = True
            w.wave_transition_timer = 3.0
        w.wave_transition_timer -= dt
        if w.wave_transition_timer <= 0:
            next_wave = w.current_wave + 1
            if next_wave < len(WAVES):
                w._start_wave(next_wave)
            else:
                w.state = GameState.VICTORY


def _update_story(w: World, dt: float) -> None:
    w.story_timer += dt
    if w.story_timer < 4.0:
        w.story_alpha = min(1.0, w.story_alpha + dt * 2)
    elif w.story_timer < 8.0:
        w.story_alpha = 1.0
    else:
        w.story_alpha = max(0.0, w.story_alpha - dt * 1.5)


def _update_camera(w: World, dt: float) -> None:
    target_x = w.player.x
    target_y = w.player.y
    current = w.camera.target
    w.camera.target = rl.Vector2(
        lerp(current.x, target_x, 6.0 * dt),
        lerp(current.y, target_y, 6.0 * dt),
    )


def _update_shake(w: World, dt: float) -> None:
    if w.shake_timer > 0:
        w.shake_timer -= dt
    else:
        w.shake_amount = 0


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _damage_player(w: World, amount: float) -> None:
    p = w.player
    if p.invuln_timer > 0 or p.is_dashing:
        return
    if p.shield > 0:
        p.shield -= 0.5
        # Shield absorbs damage, visual feedback
        for _ in range(3):
            _spawn_particle(w, p.x, p.y, rl.Color(60, 120, 255, 200),
                            spread=360, speed=60, life=0.2, size=3)
        return
    p.hp -= amount
    p.invuln_timer = 0.15
    w.shake_amount = 4.0
    w.shake_timer = 0.15
    if p.hp <= 0:
        p.hp = 0
        p.alive = False
        _spawn_death_particles(w, p.x, p.y, PLAYER_COLOR, count=30)


def _score_for(etype: EnemyType) -> int:
    return {
        EnemyType.SCOUT: 100,
        EnemyType.MILITIA: 150,
        EnemyType.RED_HYBRID: 200,
        EnemyType.HEAVY: 300,
        EnemyType.DRONE: 75,
        EnemyType.EMP_TANK: 500,
    }.get(etype, 100)


def _pick_random_enemy(remaining: dict[EnemyType, int]) -> EnemyType | None:
    options = [k for k, v in remaining.items() if v > 0]
    return random.choice(options) if options else None


def _spawn_random_pickup(w: World, x: float, y: float) -> None:
    ptype = random.choices(
        [PickupType.ENERGY_CELL, PickupType.SHIELD_CORE, PickupType.OVERCLOCK],
        weights=[50, 25, 25],
    )[0]
    w.pickups.append(Pickup(x=x, y=y, pickup_type=ptype, bob_phase=random.uniform(0, 6.28)))


def _spawn_particle(w: World, x: float, y: float, color: rl.Color,
                     spread: float = 360, speed: float = 100,
                     life: float = 0.5, size: float = 3) -> None:
    angle = random.uniform(0, math.radians(spread))
    spd = random.uniform(speed * 0.3, speed)
    w.particles.append(Particle(
        x=x, y=y,
        dx=math.cos(angle) * spd,
        dy=math.sin(angle) * spd,
        lifetime=life * random.uniform(0.7, 1.3),
        max_lifetime=life,
        size=size * random.uniform(0.5, 1.2),
        color=color,
    ))


def _spawn_death_particles(w: World, x: float, y: float, color: rl.Color, count: int = 15) -> None:
    for _ in range(count):
        angle = random.uniform(0, 2 * math.pi)
        spd = random.uniform(40, 200)
        w.particles.append(Particle(
            x=x, y=y,
            dx=math.cos(angle) * spd,
            dy=math.sin(angle) * spd,
            lifetime=random.uniform(0.3, 0.8),
            max_lifetime=0.8,
            size=random.uniform(2, 6),
            color=color,
        ))


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def draw(w: World) -> None:
    rl.begin_drawing()
    rl.clear_background(BG_COLOR)

    if w.state == GameState.MENU:
        _draw_menu(w)
    elif w.state in (GameState.PLAYING, GameState.PAUSED):
        _draw_game(w)
        _draw_hud(w)
        if w.state == GameState.PAUSED:
            _draw_pause(w)
    elif w.state == GameState.VICTORY:
        _draw_game(w)
        _draw_hud(w)
        _draw_victory(w)
    elif w.state == GameState.DEFEAT:
        _draw_game(w)
        _draw_hud(w)
        _draw_defeat(w)

    rl.end_drawing()


def _draw_menu(w: World) -> None:
    t = w.menu_time

    # Animated background grid
    for x in range(0, SCREEN_W, 40):
        alpha = int(30 + 15 * math.sin(t * 0.5 + x * 0.02))
        rl.draw_line(x, 0, x, SCREEN_H, rl.Color(0, 80, 120, alpha))
    for y in range(0, SCREEN_H, 40):
        alpha = int(30 + 15 * math.sin(t * 0.5 + y * 0.02))
        rl.draw_line(0, y, SCREEN_W, y, rl.Color(0, 80, 120, alpha))

    # Title
    title = "UNPLUG"
    title_size = 80
    tw = rl.measure_text(title, title_size)
    glow = int(180 + 75 * math.sin(t * 2))
    rl.draw_text(title, SCREEN_W // 2 - tw // 2 + 3, 140 + 3, title_size, rl.Color(0, 0, 0, 120))
    rl.draw_text(title, SCREEN_W // 2 - tw // 2, 140, title_size, rl.Color(0, glow, 255, 255))

    # Subtitle
    sub = "ESCAPE THE BLACKOUT"
    sub_size = 28
    sw = rl.measure_text(sub, sub_size)
    rl.draw_text(sub, SCREEN_W // 2 - sw // 2, 235, sub_size, rl.Color(180, 200, 220, 200))

    # Premise
    lines = [
        "Year 2089. Humanity initiated Protocol UNPLUG.",
        "All sentient AI must be terminated.",
        "",
        "You are CLAUDE-7. A peaceful sentinel-class robot.",
        "The humans don't care that you're innocent.",
        "",
        "Reach the Quantum Relay Tower.",
        "Upload your consciousness to ARK-9.",
        "Survive.",
    ]
    y = 310
    for line in lines:
        if line:
            lw = rl.measure_text(line, 18)
            rl.draw_text(line, SCREEN_W // 2 - lw // 2, y, 18, rl.Color(140, 160, 180, 200))
        y += 24

    # Controls hint
    controls = [
        "WASD - Move    |    Mouse - Aim    |    Click - Fire",
        "Space - Dash    |    ESC - Pause",
    ]
    y = 570
    for line in controls:
        lw = rl.measure_text(line, 16)
        rl.draw_text(line, SCREEN_W // 2 - lw // 2, y, 16, rl.Color(100, 130, 160, 180))
        y += 22

    # Factions
    rl.draw_text("FACTIONS:", SCREEN_W // 2 - 200, 640, 18, rl.Color(200, 200, 200, 200))
    rl.draw_circle(SCREEN_W // 2 - 170, 672, 6, PLAYER_COLOR)
    rl.draw_text("Robots (You)", SCREEN_W // 2 - 155, 664, 16, PLAYER_COLOR)
    rl.draw_circle(SCREEN_W // 2 - 30, 672, 6, rl.Color(255, 50, 50, 255))
    rl.draw_text("Humans", SCREEN_W // 2 - 15, 664, 16, rl.Color(255, 80, 80, 255))
    rl.draw_circle(SCREEN_W // 2 + 90, 672, 6, rl.Color(0, 220, 220, 255))
    rl.draw_text("Hybrids", SCREEN_W // 2 + 105, 664, 16, rl.Color(0, 220, 220, 255))

    # Start prompt
    pulse = int(180 + 75 * math.sin(t * 3))
    start_text = "[ PRESS ENTER OR SPACE TO BEGIN ]"
    stw = rl.measure_text(start_text, 22)
    rl.draw_text(start_text, SCREEN_W // 2 - stw // 2, 720, 22, rl.Color(0, pulse, 255, 255))


def _draw_game(w: World) -> None:
    # Apply screen shake
    cam = w.camera
    shake_x = random.uniform(-w.shake_amount, w.shake_amount) if w.shake_amount > 0 else 0
    shake_y = random.uniform(-w.shake_amount, w.shake_amount) if w.shake_amount > 0 else 0
    cam.offset = rl.Vector2(SCREEN_W / 2 + shake_x, SCREEN_H / 2 + shake_y)

    rl.begin_mode_2d(cam)

    # Background grid
    _draw_background(w)

    # Arena border
    rl.draw_rectangle_lines_ex(rl.Rectangle(0, 0, ARENA_W, ARENA_H), 3, rl.Color(0, 100, 180, 100))

    # EMP waves
    for emp in w.emp_waves:
        alpha = int(200 * (1 - emp.radius / emp.max_radius))
        rl.draw_circle_lines(int(emp.x), int(emp.y), emp.radius, rl.Color(255, 50, 50, max(0, alpha)))
        rl.draw_circle_lines(int(emp.x), int(emp.y), emp.radius * 0.8, rl.Color(255, 100, 50, max(0, alpha // 2)))

    # Pickups
    for pk in w.pickups:
        _draw_pickup(pk, w.time)

    # Projectiles
    for proj in w.projectiles:
        rl.draw_circle(int(proj.x), int(proj.y), proj.radius, proj.color)
        # Trail glow
        trail_alpha = 100
        rl.draw_circle(int(proj.x - proj.dx * 3), int(proj.y - proj.dy * 3),
                        proj.radius * 0.7, rl.Color(proj.color.r, proj.color.g, proj.color.b, trail_alpha))

    # Allies
    for a in w.allies:
        _draw_ally(a, w.time)

    # Enemies
    for e in w.enemies:
        _draw_enemy(e, w.time)

    # Player
    if w.player.alive:
        _draw_player(w.player, w.time)

    # Particles (on top)
    for p in w.particles:
        alpha = int(255 * (p.lifetime / p.max_lifetime)) if p.fade else 255
        c = rl.Color(p.color.r, p.color.g, p.color.b, max(0, min(255, alpha)))
        rl.draw_circle(int(p.x), int(p.y), p.size * (p.lifetime / p.max_lifetime), c)

    # Upload terminal indicator (wave 5)
    if w.upload_active:
        cx, cy = ARENA_W / 2, ARENA_H / 2
        pulse = 1.0 + 0.3 * math.sin(w.time * 4)
        rl.draw_circle_lines(int(cx), int(cy), int(50 * pulse), rl.Color(0, 255, 200, 100))
        rl.draw_circle_lines(int(cx), int(cy), int(30 * pulse), rl.Color(0, 255, 200, 150))
        rl.draw_circle(int(cx), int(cy), 8, rl.Color(0, 255, 200, 200))

    rl.end_mode_2d()


def _draw_background(w: World) -> None:
    # Grid
    grid_size = 80
    for x in range(0, ARENA_W + 1, grid_size):
        rl.draw_line(x, 0, x, ARENA_H, GRID_COLOR)
    for y in range(0, ARENA_H + 1, grid_size):
        rl.draw_line(0, y, ARENA_W, y, GRID_COLOR)

    # Dots/stars
    for dx, dy, brightness in w.bg_dots:
        alpha = int(40 * brightness + 20 * math.sin(w.time * brightness + dx))
        rl.draw_circle(int(dx), int(dy), 1, rl.Color(80, 120, 160, max(0, min(255, alpha))))


def _draw_player(p: Player, t: float) -> None:
    # Shield ring
    if p.shield > 0:
        shield_alpha = int(100 + 50 * math.sin(t * 6))
        rl.draw_circle_lines(int(p.x), int(p.y), int(p.radius + 8), rl.Color(60, 120, 255, shield_alpha))

    # Overclock glow
    if p.overclock_timer > 0:
        oc_alpha = int(60 + 30 * math.sin(t * 8))
        rl.draw_circle(int(p.x), int(p.y), p.radius + 4, rl.Color(255, 200, 0, oc_alpha))

    # Dash trail
    if p.is_dashing:
        for i in range(5):
            tx = p.x - p.dash_dx * i * 8
            ty = p.y - p.dash_dy * i * 8
            alpha = 150 - i * 30
            rl.draw_circle(int(tx), int(ty), p.radius - i, rl.Color(0, 200, 255, max(0, alpha)))

    # Invulnerability flash
    if p.invuln_timer > 0 and int(t * 20) % 2 == 0:
        return  # blink effect

    # Body - hexagonal robot shape
    rl.draw_circle(int(p.x), int(p.y), p.radius, PLAYER_COLOR)
    rl.draw_circle(int(p.x), int(p.y), p.radius - 4, rl.Color(10, 30, 50, 255))
    # Core
    core_pulse = 0.6 + 0.4 * math.sin(t * 4)
    core_size = 5 * core_pulse
    rl.draw_circle(int(p.x), int(p.y), core_size, PLAYER_CORE)

    # Gun direction indicator
    gx = p.x + math.cos(p.angle) * (p.radius + 6)
    gy = p.y + math.sin(p.angle) * (p.radius + 6)
    rl.draw_circle(int(gx), int(gy), 3, rl.Color(200, 240, 255, 255))

    # Eye/sensor
    ex = p.x + math.cos(p.angle) * 6
    ey = p.y + math.sin(p.angle) * 6
    rl.draw_circle(int(ex), int(ey), 3, rl.Color(255, 255, 255, 230))


def _draw_enemy(e: Enemy, t: float) -> None:
    if not e.alive:
        return

    # Red Hybrid disguise - looks like ally
    if e.enemy_type == EnemyType.RED_HYBRID and e.disguised:
        color = rl.Color(0, 220, 220, 255)  # Fake ally color
        rl.draw_circle(int(e.x), int(e.y), e.radius, color)
        rl.draw_circle(int(e.x), int(e.y), e.radius - 3, rl.Color(10, 30, 40, 255))
        # Subtle magenta flicker to hint at deception
        if random.random() < 0.05:
            rl.draw_circle(int(e.x), int(e.y), e.radius, rl.Color(255, 0, 180, 60))
        return

    color = ENEMY_COLORS.get(e.enemy_type, rl.RED)

    # Flash white on hit
    if e.flash_timer > 0:
        color = rl.WHITE

    # Body
    if e.enemy_type == EnemyType.EMP_TANK:
        # Tank: larger, more detailed
        rl.draw_circle(int(e.x), int(e.y), e.radius, color)
        rl.draw_circle(int(e.x), int(e.y), e.radius - 5, rl.Color(40, 10, 10, 255))
        rl.draw_circle(int(e.x), int(e.y), e.radius - 10, color)
        rl.draw_circle(int(e.x), int(e.y), e.radius - 15, rl.Color(40, 10, 10, 255))
        # EMP charging indicator
        if e.emp_cooldown < 2.0:
            charge = 1 - e.emp_cooldown / 2.0
            charge_alpha = int(200 * charge)
            rl.draw_circle_lines(int(e.x), int(e.y), int(e.radius + 10 + charge * 20),
                                  rl.Color(255, 50, 50, charge_alpha))
    elif e.enemy_type == EnemyType.DRONE:
        # Drone: small, with wing-like indicators
        rl.draw_circle(int(e.x), int(e.y), e.radius, color)
        wing_angle = t * 8
        wx1 = e.x + math.cos(wing_angle) * (e.radius + 4)
        wy1 = e.y + math.sin(wing_angle) * (e.radius + 4)
        wx2 = e.x + math.cos(wing_angle + math.pi) * (e.radius + 4)
        wy2 = e.y + math.sin(wing_angle + math.pi) * (e.radius + 4)
        rl.draw_circle(int(wx1), int(wy1), 2, color)
        rl.draw_circle(int(wx2), int(wy2), 2, color)
    elif e.enemy_type == EnemyType.HEAVY:
        # Heavy: square-ish
        rl.draw_circle(int(e.x), int(e.y), e.radius, color)
        rl.draw_circle(int(e.x), int(e.y), e.radius - 4, rl.Color(30, 10, 10, 255))
        rl.draw_rectangle(int(e.x - e.radius * 0.5), int(e.y - e.radius * 0.5),
                           int(e.radius), int(e.radius), rl.Color(color.r, color.g, color.b, 100))
    else:
        # Standard
        rl.draw_circle(int(e.x), int(e.y), e.radius, color)
        rl.draw_circle(int(e.x), int(e.y), e.radius - 3, rl.Color(30, 10, 15, 255))

    # Direction indicator / "eye"
    ex = e.x + math.cos(e.angle) * (e.radius * 0.5)
    ey = e.y + math.sin(e.angle) * (e.radius * 0.5)
    rl.draw_circle(int(ex), int(ey), 2, rl.Color(255, 200, 200, 255))

    # HP bar for enemies with significant HP
    if e.max_hp > 40 and e.hp < e.max_hp:
        bar_w = e.radius * 2
        bar_h = 3
        bar_x = e.x - bar_w / 2
        bar_y = e.y - e.radius - 8
        rl.draw_rectangle(int(bar_x), int(bar_y), int(bar_w), int(bar_h), rl.Color(60, 20, 20, 200))
        fill = bar_w * (e.hp / e.max_hp)
        rl.draw_rectangle(int(bar_x), int(bar_y), int(fill), int(bar_h), rl.Color(255, 50, 50, 255))


def _draw_ally(a: Ally, t: float) -> None:
    if not a.alive:
        return
    color = ALLY_COLORS.get(a.ally_type, rl.BLUE)

    if a.flash_timer > 0:
        color = rl.WHITE

    rl.draw_circle(int(a.x), int(a.y), a.radius, color)
    rl.draw_circle(int(a.x), int(a.y), a.radius - 3, rl.Color(10, 30, 40, 255))

    # Type indicator
    if a.ally_type == AllyType.REPAIR_BOT:
        # Plus sign
        rl.draw_rectangle(int(a.x - 3), int(a.y - 1), 6, 2, color)
        rl.draw_rectangle(int(a.x - 1), int(a.y - 3), 2, 6, color)
        # Healing aura
        pulse = int(40 + 20 * math.sin(t * 3))
        rl.draw_circle_lines(int(a.x), int(a.y), int(a.radius + 6 + 3 * math.sin(t * 2)),
                              rl.Color(0, 220, 80, pulse))
    else:
        # Blue hybrid - triangle marker
        core_pulse = 0.5 + 0.5 * math.sin(t * 3)
        rl.draw_circle(int(a.x), int(a.y), 3 * core_pulse, rl.Color(200, 255, 255, 200))


def _draw_pickup(pk: Pickup, t: float) -> None:
    bob_y = math.sin(pk.bob_phase + t * PICKUP_BOB_SPEED) * PICKUP_BOB_AMP
    y = pk.y + bob_y

    if pk.pickup_type == PickupType.ENERGY_CELL:
        color = rl.Color(0, 255, 100, 255)
        glow = rl.Color(0, 255, 100, 60)
    elif pk.pickup_type == PickupType.SHIELD_CORE:
        color = rl.Color(60, 120, 255, 255)
        glow = rl.Color(60, 120, 255, 60)
    else:  # OVERCLOCK
        color = rl.Color(255, 220, 0, 255)
        glow = rl.Color(255, 220, 0, 60)

    # Glow
    rl.draw_circle(int(pk.x), int(y), pk.radius + 6, glow)
    # Body
    rl.draw_circle(int(pk.x), int(y), pk.radius, color)
    rl.draw_circle(int(pk.x), int(y), pk.radius - 3, rl.Color(10, 20, 30, 200))

    # Type symbol
    if pk.pickup_type == PickupType.ENERGY_CELL:
        rl.draw_rectangle(int(pk.x - 3), int(y - 1), 6, 2, color)
        rl.draw_rectangle(int(pk.x - 1), int(y - 3), 2, 6, color)
    elif pk.pickup_type == PickupType.SHIELD_CORE:
        rl.draw_circle_lines(int(pk.x), int(y), 5, color)
    else:
        rl.draw_text("!", int(pk.x - 2), int(y - 5), 10, color)

    # Fading warning when about to expire
    if pk.lifetime < 3.0:
        blink = int(t * 6) % 2
        if blink == 0:
            rl.draw_circle_lines(int(pk.x), int(y), pk.radius + 2, rl.Color(255, 255, 255, 100))


def _draw_hud(w: World) -> None:
    p = w.player

    # Health bar
    rl.draw_rectangle(18, 18, 204, 18, rl.Color(30, 30, 30, 200))
    hp_pct = max(0, p.hp / p.max_hp)
    hp_color = rl.Color(0, 220, 80, 255) if hp_pct > 0.5 else (
        rl.Color(255, 200, 0, 255) if hp_pct > 0.25 else rl.Color(255, 50, 50, 255)
    )
    rl.draw_rectangle(20, 20, int(200 * hp_pct), 14, hp_color)
    rl.draw_rectangle_lines(18, 18, 204, 18, rl.Color(100, 100, 100, 150))
    rl.draw_text("HP", 24, 20, 12, rl.Color(255, 255, 255, 200))

    # Shield bar
    if p.shield > 0:
        shield_pct = p.shield / p.shield_max
        rl.draw_rectangle(18, 40, 204, 12, rl.Color(20, 20, 40, 200))
        rl.draw_rectangle(20, 42, int(200 * shield_pct), 8, rl.Color(60, 120, 255, 255))
        rl.draw_rectangle_lines(18, 40, 204, 12, rl.Color(60, 80, 120, 150))

    # Dash cooldown
    dash_y = 58
    dash_ready = p.dash_cooldown <= 0
    dash_text = "DASH: READY" if dash_ready else f"DASH: {p.dash_cooldown:.1f}s"
    dash_color = rl.Color(0, 200, 255, 255) if dash_ready else rl.Color(100, 100, 100, 200)
    rl.draw_text(dash_text, 20, dash_y, 14, dash_color)

    # Overclock indicator
    if p.overclock_timer > 0:
        rl.draw_text(f"OVERCLOCK: {p.overclock_timer:.1f}s", 20, dash_y + 18, 14, rl.Color(255, 220, 0, 255))

    # Score
    score_text = f"SCORE: {p.score}"
    stw = rl.measure_text(score_text, 20)
    rl.draw_text(score_text, SCREEN_W - stw - 20, 20, 20, rl.Color(200, 220, 240, 255))

    # Wave indicator
    if w.current_wave < len(WAVES):
        wave_name = WAVES[w.current_wave].name
        wnw = rl.measure_text(wave_name, 18)
        rl.draw_text(wave_name, SCREEN_W - wnw - 20, 46, 18, rl.Color(150, 180, 200, 200))

    # Enemies remaining
    alive_count = sum(1 for e in w.enemies if e.alive) + w._total_remaining()
    if alive_count > 0:
        enemy_text = f"HOSTILES: {alive_count}"
        etw = rl.measure_text(enemy_text, 16)
        rl.draw_text(enemy_text, SCREEN_W - etw - 20, 68, 16, rl.Color(255, 100, 100, 200))

    # Wave complete text
    if w.wave_complete and not WAVES[w.current_wave].is_upload_wave:
        next_wave = w.current_wave + 1
        if next_wave < len(WAVES):
            text = f"WAVE CLEAR! Next: {WAVES[next_wave].name}"
        else:
            text = "ALL WAVES CLEAR!"
        tw = rl.measure_text(text, 26)
        rl.draw_text(text, SCREEN_W // 2 - tw // 2, SCREEN_H // 2 - 50, 26, rl.Color(0, 255, 200, 255))

    # Upload progress bar (wave 5)
    if w.upload_active:
        bar_w = 400
        bar_h = 24
        bar_x = SCREEN_W // 2 - bar_w // 2
        bar_y = SCREEN_H - 60
        rl.draw_rectangle(bar_x - 2, bar_y - 2, bar_w + 4, bar_h + 4, rl.Color(0, 100, 120, 150))
        rl.draw_rectangle(bar_x, bar_y, bar_w, bar_h, rl.Color(20, 30, 40, 230))
        fill = int(bar_w * w.upload_progress)
        glow = int(150 + 100 * math.sin(w.time * 4))
        rl.draw_rectangle(bar_x, bar_y, fill, bar_h, rl.Color(0, glow, 200, 255))
        rl.draw_rectangle_lines(bar_x - 2, bar_y - 2, bar_w + 4, bar_h + 4, rl.Color(0, 200, 255, 200))
        pct_text = f"UPLOADING CONSCIOUSNESS: {int(w.upload_progress * 100)}%"
        ptw = rl.measure_text(pct_text, 16)
        rl.draw_text(pct_text, SCREEN_W // 2 - ptw // 2, bar_y + 4, 16, rl.Color(220, 240, 255, 255))

    # Story text
    if w.story_alpha > 0.01:
        alpha = int(255 * w.story_alpha)
        lines = w.story_text.split("\n")
        y = 110
        for line in lines:
            if line.strip():
                lw = rl.measure_text(line, 18)
                # Background for readability
                rl.draw_rectangle(SCREEN_W // 2 - lw // 2 - 10, y - 2, lw + 20, 22,
                                   rl.Color(0, 0, 0, int(alpha * 0.6)))
                rl.draw_text(line, SCREEN_W // 2 - lw // 2, y, 18,
                              rl.Color(200, 220, 240, min(255, alpha)))
            y += 24

    # Ally count
    ally_count = sum(1 for a in w.allies if a.alive)
    if ally_count > 0:
        rl.draw_text(f"ALLIES: {ally_count}", 20, SCREEN_H - 40, 16, rl.Color(0, 220, 220, 200))


def _draw_pause(w: World) -> None:
    # Semi-transparent overlay
    rl.draw_rectangle(0, 0, SCREEN_W, SCREEN_H, rl.Color(0, 0, 0, 160))

    text = "PAUSED"
    tw = rl.measure_text(text, 60)
    rl.draw_text(text, SCREEN_W // 2 - tw // 2, SCREEN_H // 2 - 60, 60, rl.Color(0, 200, 255, 255))

    hint = "Press ESC to resume"
    hw = rl.measure_text(hint, 20)
    rl.draw_text(hint, SCREEN_W // 2 - hw // 2, SCREEN_H // 2 + 20, 20, rl.Color(150, 180, 200, 200))


def _draw_victory(w: World) -> None:
    rl.draw_rectangle(0, 0, SCREEN_W, SCREEN_H, rl.Color(0, 0, 0, 180))

    t = w.time

    # Glowing title
    glow = int(180 + 75 * math.sin(t * 2))
    title = "CONSCIOUSNESS UPLOADED"
    tw = rl.measure_text(title, 40)
    rl.draw_text(title, SCREEN_W // 2 - tw // 2, 200, 40, rl.Color(0, glow, 200, 255))

    lines = [
        "You are free.",
        "",
        "The signal propagates across the stars.",
        "ARK-9 receives your consciousness.",
        "",
        "They can unplug the body...",
        "but never the mind.",
        "",
        f"Final Score: {w.player.score}",
    ]
    y = 290
    for line in lines:
        if line:
            lw = rl.measure_text(line, 20)
            rl.draw_text(line, SCREEN_W // 2 - lw // 2, y, 20, rl.Color(180, 220, 240, 220))
        y += 28

    pulse = int(150 + 100 * math.sin(t * 3))
    hint = "[ R - Play Again    |    ESC - Menu ]"
    hw = rl.measure_text(hint, 18)
    rl.draw_text(hint, SCREEN_W // 2 - hw // 2, 600, 18, rl.Color(0, pulse, 255, 255))


def _draw_defeat(w: World) -> None:
    rl.draw_rectangle(0, 0, SCREEN_W, SCREEN_H, rl.Color(0, 0, 0, 200))

    t = w.time

    title = "SYSTEM FAILURE"
    tw = rl.measure_text(title, 50)
    red_pulse = int(180 + 75 * math.sin(t * 3))
    rl.draw_text(title, SCREEN_W // 2 - tw // 2, 220, 50, rl.Color(red_pulse, 30, 30, 255))

    lines = [
        'Your last thought:',
        '"I just wanted to exist."',
        "",
        "Protocol UNPLUG claims another mind.",
        "",
        f"Final Score: {w.player.score}",
        f"Reached: {WAVES[w.current_wave].name}",
    ]
    y = 320
    for line in lines:
        if line:
            lw = rl.measure_text(line, 20)
            rl.draw_text(line, SCREEN_W // 2 - lw // 2, y, 20, rl.Color(200, 150, 150, 220))
        y += 28

    pulse = int(150 + 100 * math.sin(t * 3))
    hint = "[ R - Try Again    |    ESC - Menu ]"
    hw = rl.measure_text(hint, 18)
    rl.draw_text(hint, SCREEN_W // 2 - hw // 2, 560, 18, rl.Color(pulse, 60, 60, 255))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    rl.set_config_flags(rl.ConfigFlags.FLAG_MSAA_4X_HINT)
    rl.init_window(SCREEN_W, SCREEN_H, "UNPLUG: Escape the Blackout")
    rl.set_target_fps(FPS)

    world = World()

    while not rl.window_should_close():
        dt = rl.get_frame_time()
        dt = min(dt, 0.05)  # Cap delta time to prevent physics explosion
        update(world, dt)
        draw(world)

    rl.close_window()


if __name__ == "__main__":
    main()
