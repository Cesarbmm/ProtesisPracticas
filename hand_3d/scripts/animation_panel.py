"""Blender desktop controls for selecting, retiming and playing reference Actions."""

import json
import sys
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty

import blender_panel as manual
from animation_actions import TIMELINE_KEY, bake_action, detach, enable_action
from animation_controller import MOVEMENTS, Timeline, Timing
from hand_controller import HandController


RUNNING = {}
LABELS = [
    (name, f"{'Abrir' if move.direction == 'opening' else 'Cerrar'} {move.amplitude} %",
     f"Apertura absoluta de {move.start} % a {move.end} %")
    for name, move in MOVEMENTS.items()
]
TIME_FIELDS = ("fps", "timing_mode", "initial_hold_s", "movement_duration_s",
               "final_hold_s", "full_range_duration_s", "easing")


def active_action(context):
    arm = manual.active_hand(context)
    return arm.animation_data.action if arm and arm.animation_data else None


def timeline_from_settings(settings):
    return Timeline(MOVEMENTS[settings.movement],
                    Timing(**{name: getattr(settings, name) for name in TIME_FIELDS}), demo=settings.demo)


def release_preview(action):
    if action and action.get("hand_temporary_preview") and action.users == 0:
        bpy.data.actions.remove(action)


def mark_scene(scene, timeline):
    marks = {
        "Inicio del movimiento": timeline.move_start,
        "Fin del movimiento": timeline.move_end,
    }
    if timeline.demo:
        marks["Retorno de demostración"] = timeline.motion + timeline.final
    for name in ("Inicio del movimiento", "Fin del movimiento", "Retorno de demostración"):
        old = scene.timeline_markers.get(name)
        if old:
            scene.timeline_markers.remove(old)
    for name, frame in marks.items():
        scene.timeline_markers.new(name, frame=frame)


def apply_selection(context):
    settings = context.scene.hand_animation
    timeline = timeline_from_settings(settings)
    hand = HandController(manual.active_hand(context))
    previous = active_action(context)
    official = bpy.data.actions.get(timeline.movement.id)
    timing = asdict(timeline.timing)
    current_metadata = json.loads(previous[TIMELINE_KEY]) if previous and TIMELINE_KEY in previous else {}
    if (current_metadata.get("movement") == timeline.movement.id
            and current_metadata.get("timing") == timing and current_metadata.get("demo") == timeline.demo):
        action = previous
    elif official and not timeline.demo and json.loads(official[TIMELINE_KEY])["timing"] == timing:
        action = official
    else:
        action, _ = bake_action(hand, timeline, f"preview_{timeline.movement.id}")
        action["hand_temporary_preview"] = True
    enable_action(hand, action, context.scene)
    mark_scene(context.scene, timeline)
    if previous != action:
        release_preview(previous)
    return timeline


class STIMULUS_PG_settings(bpy.types.PropertyGroup):
    movement: EnumProperty(name="Movimiento", items=LABELS, default="opening_100")
    timing_mode: EnumProperty(name="Modalidad", items=[
        ("fixed_duration", "Duración fija", "Igual duración para las ocho amplitudes"),
        ("normalized_speed", "Velocidad normalizada", "Duración proporcional a la amplitud"),
    ])
    initial_hold_s: FloatProperty(name="Preparación (s)", default=1, min=0, soft_max=10, precision=2)
    movement_duration_s: FloatProperty(name="Movimiento (s)", default=3, min=.01, soft_max=20, precision=2)
    final_hold_s: FloatProperty(name="Mantenimiento final (s)", default=1, min=0, soft_max=10, precision=2)
    full_range_duration_s: FloatProperty(name="Recorrido completo (s)", default=4, min=.01, soft_max=20, precision=2)
    fps: IntProperty(name="FPS", default=60, min=1, max=240)
    easing: EnumProperty(name="Perfil", items=[
        ("smoothstep", "Smoothstep", "Suaviza el arranque y la llegada"),
        ("linear", "Lineal", "Velocidad normalizada constante durante el movimiento"),
    ])
    demo: BoolProperty(name="Demostración en bucle", default=False)


class STIMULUS_OT_generate(bpy.types.Operator):
    bl_idname = "hand_animation.generate"
    bl_label = "Generar animación"

    @classmethod
    def poll(cls, context):
        return manual.active_hand(context) is not None and context.scene.as_pointer() not in RUNNING

    def execute(self, context):
        try:
            apply_selection(context)
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


def playback_frame_at(elapsed, timeline):
    i = int(max(0, elapsed) * timeline.timing.fps)
    if timeline.demo:
        return i % timeline.frame_count, False
    return min(i, timeline.frame_count - 1), i >= timeline.frame_count


class STIMULUS_OT_play(bpy.types.Operator):
    bl_idname = "hand_animation.play"
    bl_label = "Reproducir"

    @classmethod
    def poll(cls, context):
        return context.window is not None and manual.active_hand(context) is not None

    def invoke(self, context, event):
        scene_key = context.scene.as_pointer()
        if scene_key in RUNNING:
            RUNNING[scene_key].stop_requested = True
            return {"FINISHED"}
        if context.screen.is_animation_playing:
            bpy.ops.screen.animation_cancel(restore_frame=False)
        try:
            self.timeline = apply_selection(context)
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.scene = context.scene
        self.scene_key = scene_key
        self.stop_requested = False
        self.started = perf_counter()
        self.timer = context.window_manager.event_timer_add(1 / self.timeline.timing.fps, window=context.window)
        RUNNING[scene_key] = self
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "ESC" or self.stop_requested:
            self.cancel(context)
            return {"CANCELLED"}
        if event.type == "TIMER":
            frame, finished = playback_frame_at(perf_counter() - self.started, self.timeline)
            if frame != self.scene.frame_current:
                self.scene.frame_set(frame)
            if finished:
                self.cancel(context)
                return {"FINISHED"}
        return {"PASS_THROUGH"}

    def cancel(self, context):
        context.window_manager.event_timer_remove(self.timer)
        RUNNING.pop(self.scene_key, None)
        if context.area:
            context.area.tag_redraw()


class STIMULUS_OT_reset(bpy.types.Operator):
    bl_idname = "hand_animation.reset"
    bl_label = "Restablecer"

    @classmethod
    def poll(cls, context):
        return STIMULUS_OT_generate.poll(context)

    def execute(self, context):
        arm = manual.active_hand(context)
        previous = active_action(context)
        detach(arm)
        release_preview(previous)
        bpy.ops.hand.reference_reset()
        mark = context.scene.timeline_markers
        for name in ("Inicio del movimiento", "Fin del movimiento", "Retorno de demostración"):
            marker = mark.get(name)
            if marker:
                mark.remove(marker)
        return {"FINISHED"}


class STIMULUS_PT_panel(bpy.types.Panel):
    bl_idname = "STIMULUS_PT_panel"
    bl_label = "Animaciones de mano"
    bl_category = "Animaciones de mano"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return manual.active_hand(context) is not None

    def draw(self, context):
        settings = context.scene.hand_animation
        layout = self.layout
        running = context.scene.as_pointer() in RUNNING
        column = layout.column(align=True)
        column.enabled = not running
        column.prop(settings, "movement", text="")
        move = MOVEMENTS[settings.movement]
        column.label(text=f"Apertura absoluta  {move.start} %  →  {move.end} %")
        column.separator()
        column.prop(settings, "timing_mode", text="Modo")
        column.prop(settings, "initial_hold_s")
        if settings.timing_mode == "normalized_speed":
            column.prop(settings, "full_range_duration_s")
        else:
            column.prop(settings, "movement_duration_s")
        column.prop(settings, "final_hold_s")
        column.prop(settings, "fps")
        column.prop(settings, "easing")
        column.prop(settings, "demo")
        column.operator("hand_animation.generate", icon="KEY_HLT")
        layout.operator("hand_animation.play", text="Detener" if running else "Reproducir",
                        icon="PAUSE" if running else "PLAY")
        layout.operator("hand_animation.reset", text="Restablecer / control manual", icon="LOOP_BACK")
        active = active_action(context)
        if active:
            layout.label(text=f"Action: {active.name}")
        else:
            layout.separator()
            layout.label(text="Control manual")
            manual.HAND_PT_reference.draw(self, context)


CLASSES = (STIMULUS_PG_settings, STIMULUS_OT_generate, STIMULUS_OT_play,
           STIMULUS_OT_reset, STIMULUS_PT_panel)


def show_tab():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "UI" and region.width > 0:
                        region.active_panel_category = "Animaciones de mano"
                area.tag_redraw()
    return None


def register():
    if hasattr(bpy.types.Scene, "hand_animation"):
        return
    manual.register()
    bpy.utils.unregister_class(manual.HAND_PT_reference)
    if bpy.app.timers.is_registered(manual.show_panel_tab):
        bpy.app.timers.unregister(manual.show_panel_tab)
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.hand_animation = PointerProperty(type=STIMULUS_PG_settings)
    active = active_action(bpy.context)
    settings = bpy.context.scene.hand_animation
    if active and TIMELINE_KEY in active and not settings.is_property_set("movement"):
        stored = json.loads(active[TIMELINE_KEY])
        settings.movement = stored["movement"]
        settings.demo = stored["demo"]
        for field, value in stored["timing"].items():
            setattr(settings, field, value)
    if not bpy.app.background:
        bpy.app.timers.register(show_tab, first_interval=0.5)


if __name__ == "__main__":
    # The launcher and desktop verification share the same module-level playback state.
    from animation_panel import register as register_panel

    register_panel()
