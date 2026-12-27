"""Windows launcher entry point and optional Blender-side UI."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, PointerProperty

from hand_controller import CONFIG_PROPERTY, HandController


def active_hand(context):
    obj = context.active_object
    if obj and obj.type == "ARMATURE" and CONFIG_PROPERTY in obj:
        return obj
    if obj and obj.parent and obj.parent.type == "ARMATURE" and CONFIG_PROPERTY in obj.parent:
        return obj.parent
    hands = [o for o in context.scene.objects if o.type == "ARMATURE" and CONFIG_PROPERTY in o]
    return hands[0] if len(hands) == 1 else None


def apply_global(armature, percent):
    controller = HandController(armature)
    if armature.get("hand_ui_synced", True):
        controller.set_opening(percent)
        armature["hand_ui_thumb"] = percent
        armature["hand_ui_thumb_original"] = False
    else:
        openings = {digit: percent for digit in controller.digits if digit != "thumb"}
        controller.set_finger_openings(openings)
    armature["hand_ui_opening"] = percent
    armature["hand_ui_original"] = False


def get_opening(settings):
    return settings.id_data.get("hand_ui_opening", 100.0)


def set_opening(settings, value):
    apply_global(settings.id_data, value)


def get_thumb(settings):
    return settings.id_data.get("hand_ui_thumb", 100.0)


def set_thumb(settings, value):
    arm = settings.id_data
    if arm.get("hand_ui_synced", True):
        apply_global(arm, value)
        return
    HandController(arm).set_thumb_opening(value)
    arm["hand_ui_thumb"] = value
    arm["hand_ui_thumb_original"] = False


def get_synced(settings):
    return settings.id_data.get("hand_ui_synced", True)


def set_synced(settings, synced):
    arm = settings.id_data
    arm["hand_ui_synced"] = bool(synced)
    if synced:
        controller = HandController(arm)
        if arm.get("hand_ui_original", False):
            controller.reset_rest_pose()
            arm["hand_ui_thumb_original"] = True
        else:
            value = get_opening(settings)
            controller.set_thumb_opening(value)
            arm["hand_ui_thumb"] = value
            arm["hand_ui_thumb_original"] = False


class HAND_PG_reference_settings(bpy.types.PropertyGroup):
    opening: FloatProperty(
        name="Apertura general", description="Posición en el recorrido de la mano",
        min=0, max=100, precision=1, subtype="PERCENTAGE", get=get_opening, set=set_opening,
    )
    thumb: FloatProperty(
        name="Pulgar", description="Apertura del pulgar cuando está independizado",
        min=0, max=100, precision=1, subtype="PERCENTAGE", get=get_thumb, set=set_thumb,
    )
    synced: BoolProperty(
        name="Sincronizar pulgar", description="Aplicar también al pulgar la apertura general",
        get=get_synced, set=set_synced,
    )


class HAND_OT_reference_preset(bpy.types.Operator):
    bl_idname = "hand.reference_preset"
    bl_label = "Seleccionar postura"
    bl_options = {"REGISTER", "UNDO"}

    percent: IntProperty(min=0, max=100)

    @classmethod
    def poll(cls, context):
        return active_hand(context) is not None

    def execute(self, context):
        apply_global(active_hand(context), float(self.percent))
        return {"FINISHED"}


class HAND_OT_reference_reset(bpy.types.Operator):
    bl_idname = "hand.reference_reset"
    bl_label = "Restablecer postura original"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return active_hand(context) is not None

    def execute(self, context):
        arm = active_hand(context)
        HandController(arm).reset_rest_pose()
        arm["hand_ui_original"] = True
        arm["hand_ui_thumb_original"] = True
        return {"FINISHED"}


class HAND_PT_reference(bpy.types.Panel):
    bl_idname = "HAND_PT_reference"
    bl_label = "Posturas de referencia"
    bl_category = "Mano"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return active_hand(context) is not None

    def draw(self, context):
        arm = active_hand(context)
        settings = arm.reference_hand_ui
        layout = self.layout
        layout.prop(settings, "opening", slider=True)
        layout.prop(settings, "synced")
        thumb = layout.row()
        thumb.enabled = not settings.synced
        thumb.prop(settings, "thumb", slider=True)
        for presets in ((0, 25, 50), (75, 100)):
            row = layout.row(align=True)
            for percent in presets:
                button = row.operator("hand.reference_preset", text=f"{percent} %")
                button.percent = percent
        layout.operator("hand.reference_reset", text="Restablecer", icon="LOOP_BACK")
        if arm.get("hand_ui_original", False):
            layout.label(text="Dedos en la postura original", icon="INFO")
        elif arm.get("hand_ui_thumb_original", False):
            layout.label(text="Pulgar en la postura original", icon="INFO")


CLASSES = (HAND_PG_reference_settings, HAND_OT_reference_preset, HAND_OT_reference_reset,
           HAND_PT_reference)


def show_panel_tab():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "UI" and region.width > 0:
                        region.active_panel_category = "Mano"
                area.tag_redraw()


def register():
    if hasattr(bpy.types.Object, "reference_hand_ui"):
        return
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.reference_hand_ui = PointerProperty(type=HAND_PG_reference_settings)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.show_region_ui = True
                area.tag_redraw()
    if not bpy.app.background:
        bpy.app.timers.register(show_panel_tab, first_interval=0.5)


def unregister():
    del bpy.types.Object.reference_hand_ui
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
