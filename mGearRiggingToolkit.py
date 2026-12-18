import maya.cmds as cmds
from mgear.shifter import guide_manager
from mgear import anim_picker
import mgear.shifter.custom_step as cstp
from mgear.core import skin
import os
import mgear
from mgear import shifter
import re
import glob
import ast
import importlib
import sys
from maya import OpenMayaUI as omui
from collections import defaultdict

# Maya 2023+ uses PySide6, older versions use PySide2
try:
    from PySide6 import QtWidgets, QtCore, QtGui
    from shiboken6 import wrapInstance
    PYSIDE_VERSION = 6
except ImportError:
    try:
        from PySide2 import QtWidgets, QtCore, QtGui
        from shiboken2 import wrapInstance
        PYSIDE_VERSION = 2
    except ImportError:
        raise ImportError("Neither PySide6 nor PySide2 found. Please check your Maya installation.")

# Detect DPI scaling
app = QtWidgets.QApplication.instance()
if app is None:
    app = QtWidgets.QApplication([])

screen = app.primaryScreen()
dpi = screen.logicalDotsPerInch()
scale_factor = dpi / 96.0  # 96 is "normal" DPI

# Apply scaling globally
if PYSIDE_VERSION == 6:
    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
else:
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

# Optional: use scale_factor in your UI
UI_SCALE = min(max(scale_factor, 0.75), 1.5)  # clamp between 0.75x and 1.5x

# Search for all Maya.env files in the Documents/maya folders
maya_env_files = glob.glob(os.path.expanduser("~/Documents/maya/*/Maya.env"))

# Find all Maya.env files
def get_mgear_customstep_path():
    """Read MGEAR_SHIFTER_CUSTOMSTEP_PATH from maya.env file"""
    maya_version = cmds.about(version=True).split()[0]

    if os.name == 'nt':  # Windows
        maya_app_dir = os.path.join(os.environ['USERPROFILE'], 'Documents', 'maya', maya_version)
    else:  # Linux/Mac
        maya_app_dir = os.path.join(os.path.expanduser('~'), 'maya', maya_version)

    maya_env_path = os.path.join(maya_app_dir, 'Maya.env')
    print(f"Maya version: {maya_version}")
    print(f"Maya env File: {maya_env_path}")

    mgear_customstep_path = None

    if os.path.exists(maya_env_path):
        with open(maya_env_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line.startswith('MGEAR_SHIFTER_CUSTOMSTEP_PATH='):
                    mgear_customstep_path = line.split('=', 1)[1].strip()
                    break
    else:
        print(f"Maya.env file not found at: {maya_env_path}")

    return mgear_customstep_path


mgear_customstep_path = get_mgear_customstep_path()

print(f"mGear Custom Step Path: {mgear_customstep_path}")

# Find mGear Icons
def find_mgear_icon_paths():
    """Find all possible paths where mGear icons could be located"""
    icon_paths = os.environ.get('XBMLANGPATH', '').split(os.pathsep)
    mgear_icon_paths = []
    for path in icon_paths:
        if path and os.path.exists(path):
            mgear_icons = [f for f in os.listdir(path) if f.startswith('mgear_') and f.endswith('.svg')]
            if mgear_icons:
                mgear_icon_paths.append(path)
    return mgear_icon_paths

mgear_paths = find_mgear_icon_paths()
print(mgear_paths)

# --------------------------------------------------------------------------
# Utility functions
# --------------------------------------------------------------------------

def validate_duplicate_joints(strip_namespaces=True):
    """
    Checks for joints sharing the same short name.
    Returns True if no duplicates, False otherwise.
    """
    joints = cmds.ls(type="joint", long=True)
    if not joints:
        print("OK: No joints in the scene.")
        return True

    name_dict = defaultdict(list)
    for j in joints:
        short = j.split("|")[-1]
        if strip_namespaces:
            short = short.split(":")[-1]
        name_dict[short].append(j)

    duplicates = {k: v for k, v in name_dict.items() if len(v) > 1}

    if duplicates:
        for name, paths in duplicates.items():
            print(f"ERROR: Duplicate joint name '{name}':")
            for path in paths:
                print(f"  {path}")
        return False

    print("OK: No duplicated joint names found.")
    return True

def show_ui():
    print("Showing mGear Rigging Toolkit UI")

def create_menu():
    """Creates a persistent top-level menu in Maya"""
    menu_name = "mGear_Rigging_Toolkit_Menu"
    if cmds.menu(menu_name, exists=True):
        cmds.deleteUI(menu_name)
    menu_control = cmds.menu(menu_name, label="mGear Rigging Toolkit", parent="MayaWindow", tearOff=True)
    cmds.menuItem(label="Open mGear Rigging Toolkit", parent=menu_control, command=lambda *args: show_ui())

def keep_single_bind_pose():
    bind_poses = cmds.ls(type='dagPose')
    bind_poses = [bp for bp in bind_poses if cmds.getAttr(bp + ".bindPose")]

    if not bind_poses:
        cmds.warning("No bind poses found in the scene.")
        return

    print("Found bind poses:", bind_poses)
    main_bind_pose = bind_poses[0]
    print("Keeping bind pose:", main_bind_pose)

    skin_clusters = cmds.ls(type='skinCluster')

    for bp in bind_poses[1:]:
        print("Processing extra bind pose:", bp)
        connected_skins = cmds.listConnections(bp, type='skinCluster') or []

        for sc in connected_skins:
            connections = cmds.listConnections(bp, plugs=True, connections=True) or []
            for src, dst in zip(connections[0::2], connections[1::2]):
                try:
                    cmds.disconnectAttr(src, dst)
                except:
                    pass
            try:
                cmds.connectAttr(main_bind_pose + ".message", sc + ".bindPose", force=True)
                print("Reconnected", sc, "to", main_bind_pose)
            except:
                pass

        try:
            cmds.delete(bp)
            print("Deleted:", bp)
        except:
            cmds.warning("Could not delete bind pose: " + bp)

    print("✓ Bind pose cleanup complete. Only one bind pose remains.")

def set_geometry_override(group_name="geometry"):
    """Enables override and sets overrideDisplayType=2 for the specified group only."""
    if not cmds.objExists(group_name):
        cmds.warning(f"Group '{group_name}' does not exist.")
        return

    override_attr = f"{group_name}.overrideEnabled"
    display_attr = f"{group_name}.overrideDisplayType"

    if cmds.objExists(override_attr):
        cmds.setAttr(override_attr, True)
    else:
        print(f"{override_attr} does not exist")

    if cmds.objExists(display_attr):
        cmds.setAttr(display_attr, 2)
    else:
        print(f"{display_attr} does not exist")

    print(f"Override enabled and displayType set to 2 for '{group_name}'.")

def delete_unused_materials():
    import maya.mel as mel
    mel.eval('MLdeleteUnused;')

def set_ui_host_from_prompt(*args):
    sels = cmds.ls(sl=True, long=True)
    if not sels:
        cmds.warning("No objects selected.")
        return

    result = cmds.promptDialog(
        title="Set UI Host",
        message="Enter UI_Host name:",
        button=["OK", "Cancel"],
        defaultButton="OK",
        cancelButton="Cancel",
        dismissString="Cancel"
    )

    if result != "OK":
        return

    host_name = cmds.promptDialog(query=True, text=True)

    for obj in sels:
        if not cmds.attributeQuery("ui_host", node=obj, exists=True):
            cmds.addAttr(obj, ln="ui_host", dt="string")
        cmds.setAttr(obj + ".ui_host", host_name, type="string")

    cmds.inViewMessage(amg=f'Set <hl>UI Host</hl> to "{host_name}"', pos='midCenter', fade=True)


def ui_host_tool():
    if cmds.window("UIHostToolWin", exists=True):
        cmds.deleteUI("UIHostToolWin")

    win = cmds.window("UIHostToolWin", title="UI Host Setter", sizeable=False)
    col = cmds.columnLayout(adj=True, rs=8, columnAlign="center")

    cmds.text(label="Select objects, then press button:")
    cmds.button(label="Set ui_host", h=40, c=set_ui_host_from_prompt)

    cmds.showWindow(win)


def put_geometry_in_group():
    if not cmds.objExists("geometry"):
        cmds.group(empty=True, name="geometry")
        grp = "geometry"
        cmds.setAttr(grp + ".useOutlinerColor", 1)
        cmds.setAttr(grp + ".outlinerColor", 0, 1, 0, type="double3")

    sel = cmds.ls(sl=True, type='transform')
    sel = [obj for obj in sel if obj != "geometry"]

    if not sel:
        all_meshes = cmds.ls(type='mesh')
        mesh_transforms = []

        for mesh in all_meshes:
            parent = cmds.listRelatives(mesh, parent=True, fullPath=True)
            if not parent:
                continue

            transform = parent[0]

            # --- NEW FILTER ---
            # Only take transforms that are parented to world (no hierarchy above)
            world_parent = cmds.listRelatives(transform, parent=True)
            if world_parent:
                continue  # skip anything inside a hierarchy

            if transform != "geometry" and transform not in mesh_transforms:
                mesh_transforms.append(transform)

        sel = mesh_transforms

    if not sel:
        cmds.warning("No valid loose geometry found to organize")
        return

    print("Moving: %s" % sel)

    try:
        cmds.parent(sel, "geometry")
        print("Moved %d object(s) under 'geometry'" % len(sel))
    except Exception as e:
        cmds.warning("Could not parent: %s" % str(e))

def get_maya_env_file():
    """Returns the full path to Maya.env for the current Maya version."""
    home = os.path.expanduser("~")
    version = cmds.about(version=True)[:4]
    env_folder = os.path.join(home, "Documents", "maya", version)

    if not os.path.exists(env_folder):
        os.makedirs(env_folder)

    env_file = os.path.join(env_folder, "Maya.env")
    return env_file


def get_dialog_style():
    """Returns the dialogStyle int matching Maya's File Dialog preference.
    fileDialog2: 1 = Maya default, 2 = OS native.
    Maya's FileDialogStyle optionVar: 1 = Maya default, 2 = OS native (same convention)."""
    try:
        for var_name in ("FileDialogStyle", "fileBrowserDialogStyle", "fileDialogStyle"):
            if cmds.optionVar(exists=var_name):
                pref = cmds.optionVar(q=var_name)
                style = pref if pref in (1, 2) else 2
                print(f"[DialogStyle] optionVar '{var_name}' = {pref} -> dialogStyle={style}")
                return style
    except Exception as e:
        print(f"[DialogStyle] Could not read preference: {e}")
    return 2  # fall back to OS native


def pick_mgear_path():
    """Ask user to pick a folder for mGear CustomStep"""
    result = cmds.fileDialog2(dialogStyle=get_dialog_style(), fileMode=3, caption="Select mGear CustomStep Folder")
    if result:
        return result[0]
    return None


def add_env_line(user_path):
    """Write the MGEAR_SHIFTER_CUSTOMSTEP_PATH line to Maya.env"""
    env_file = get_maya_env_file()
    new_line = f"MGEAR_SHIFTER_CUSTOMSTEP_PATH={user_path}"

    if os.path.exists(env_file):
        with open(env_file, "r") as f:
            lines = f.read().splitlines()
    else:
        lines = []

    found = False
    for i, line in enumerate(lines):
        if line.startswith("MGEAR_SHIFTER_CUSTOMSTEP_PATH"):
            lines[i] = new_line
            found = True
            break
    if not found:
        lines.append(new_line)

    with open(env_file, "w") as f:
        f.write("\n".join(lines) + "\n")


def set_customstep_env():
    """Main function called by button"""
    path = pick_mgear_path()
    if path:
        add_env_line(path)
        os.environ["MGEAR_SHIFTER_CUSTOMSTEP_PATH"] = path
        cmds.confirmDialog(title="mGear", message=f"Custom Step path set:\n{path}")

def ui_customstep_button():
    """Small window with only one button"""
    if cmds.window("mgearEnvWin", exists=True):
        cmds.deleteUI("mgearEnvWin")

    win = cmds.window("mgearEnvWin", title="mGear Env", sizeable=False)
    cmds.columnLayout(adj=True, rowSpacing=10, columnAlign="center")
    cmds.button(label="Set mGear CustomStep Path", command=lambda *_: set_customstep_env(), height=40)
    cmds.setParent("..")
    cmds.showWindow(win)


def show_visibility_options():
    """Open the existing mGear visibility options organizer."""
    try:
        tool_folder = r"X:\My Drive\3D Software\Maya Plugins-Scripts\_myScripts\VisibilityTool"
        if os.path.isdir(tool_folder) and tool_folder not in sys.path:
            sys.path.insert(0, tool_folder)

        visibility_tool = importlib.import_module("mgear_visibility_tool")
        importlib.reload(visibility_tool)
        visibility_tool.show()
    except Exception as error:
        cmds.warning("Could not open mGear Visibility Options: {}".format(error))

def publish_rig(guide_name):
    """
    Parents the 'geometry' group under the rig and exports it as Maya ASCII.
    Deletes everything else and saves the scene.
    """
    current_scene = cmds.file(query=True, sceneName=True)
    rig_name = cmds.getAttr(f"{guide_name}.rig_name")
    print(f"Rig name: {rig_name}")

    comments = ""

    if cmds.objExists("guide"):
        print("Guide node exists")
        if cmds.attributeQuery("comments", node="guide", exists=True):
            print("Comments attribute exists")
            comments_value = cmds.getAttr("guide.comments")
            print(f"Raw comments value: '{comments_value}' (type: {type(comments_value)})")
            if comments_value:
                comments = str(comments_value).strip()
                print(f"Processed comments: '{comments}'")
        else:
            print("Comments attribute does NOT exist on guide")
    else:
        print("Guide node does NOT exist")

    if comments:
        export_filename = f"{rig_name}_Rig_v{comments}.ma"
        print(f"Export filename WITH comments: {export_filename}")
    else:
        export_filename = f"{rig_name}.ma"
        print(f"Export filename WITHOUT comments: {export_filename}")

    if not cmds.objExists("geometry"):
        cmds.warning("'geometry' group not found!")
        return

    if not cmds.objExists(rig_name):
        cmds.warning(f"Rig '{rig_name}' not found!")
        return

    try:
        cmds.parent("geometry", rig_name)
        print(f"Successfully parented 'geometry' under '{rig_name}'")
    except Exception as e:
        cmds.warning(f"Failed to parent geometry: {e}")
        return

    all_transforms = cmds.ls(assemblies=True)

    rig_hierarchy = [rig_name]
    rig_children = cmds.listRelatives(rig_name, allDescendents=True, fullPath=True) or []
    rig_hierarchy.extend(rig_children)

    nodes_to_delete = []
    for node in all_transforms:
        if node != rig_name:
            if node not in ['persp', 'top', 'front', 'side']:
                nodes_to_delete.append(node)

    if nodes_to_delete:
        for node in nodes_to_delete:
            try:
                cmds.delete(node)
                print(f"Deleted: {node}")
            except:
                print(f"Could not delete: {node}")

    delete_unused_materials()
    print("Deleted: Unused materials")
    keep_single_bind_pose()
    print("Bind Poses Combined")
    set_geometry_override()

    for panel in cmds.getPanel(all=True):
        if "modelPanel" in panel:
            cmds.modelEditor(panel, e=True,
                             displayAppearance='smoothShaded',
                             displayTextures=True,
                             grid=False,
                             shadows=False,
                             twoSidedLighting=True,
                             lights=False,
                             displayLights='default')

    if current_scene:
        export_dir = os.path.dirname(current_scene)
    else:
        export_dir = cmds.workspace(query=True, rootDirectory=True)

    export_path = os.path.join(export_dir, export_filename)

    cmds.file(rename=export_path)
    cmds.file(save=True, type="mayaAscii", force=True)

    print(f"Rig saved successfully to: {export_path}")

    if current_scene and os.path.exists(current_scene):
        cmds.file(current_scene, open=True, force=True)
        print(f"Reopened original scene: {current_scene}")

    return export_path


def floorLightsetup(*args):
    """Toggleable floor & lights setup."""
    if cmds.objExists('FloorAndLights_Grp'):
        cmds.delete('FloorAndLights_Grp')
    else:
        buildFloorAndLights()


# ======================================================================
# FLOOR & LIGHTS CREATION
# ======================================================================
def buildFloorAndLights():
    """Creates floor, lights, viewport configuration, camera clipping, and attributes."""

    floor = cmds.polyPlane(
        name="Floor", width=3000, height=3000,
        subdivisionsX=1, subdivisionsY=1, constructionHistory=False
    )[0]

    floor_checker = cmds.polyPlane(
        name="Floor_Checker", width=3000, height=3000,
        subdivisionsX=1, subdivisionsY=1, constructionHistory=False
    )[0]
    cmds.setAttr(f"{floor_checker}.visibility", 0)

    floor_mat = cmds.shadingNode('lambert', asShader=True, name='floor_material')
    floor_sg = cmds.sets(name="floor_material_sg", empty=True, renderable=True, noSurfaceShader=True)
    cmds.connectAttr(f"{floor_mat}.outColor", f"{floor_sg}.surfaceShader")
    cmds.sets(floor, e=True, forceElement=floor_sg)

    ramp = cmds.createNode('ramp', name='floorTransparencyRamp')
    cmds.setAttr(f"{ramp}.type", 4)
    cmds.setAttr(f"{ramp}.colorEntryList[0].position", 0.3)
    cmds.setAttr(f"{ramp}.colorEntryList[1].position", 0.6)
    cmds.setAttr(f"{ramp}.colorEntryList[0].color", 0, 0, 0, type="double3")
    cmds.setAttr(f"{ramp}.colorEntryList[1].color", 1, 1, 1, type="double3")
    cmds.connectAttr(f"{ramp}.outColor", f"{floor_mat}.transparency", force=True)

    checker_mat = cmds.shadingNode('lambert', asShader=True, name='floor_checker_MAT')
    checker_sg = cmds.sets(name="floor_checker_MATSG", empty=True, renderable=True, noSurfaceShader=True)
    cmds.connectAttr(f"{checker_mat}.outColor", f"{checker_sg}.surfaceShader")
    cmds.sets(floor_checker, e=True, forceElement=checker_sg)

    checker_tex = cmds.shadingNode('checker', asTexture=True, name='floor_checker_TEX')
    cmds.connectAttr(f"{checker_tex}.outColor", f"{checker_mat}.color", force=True)

    place2d = cmds.shadingNode('place2dTexture', asUtility=True, name='floor_checker_place2d')
    cmds.connectAttr(f"{place2d}.outUV", f"{checker_tex}.uv")
    cmds.connectAttr(f"{place2d}.outUvFilterSize", f"{checker_tex}.uvFilterSize")
    cmds.setAttr(f"{place2d}.repeatU", 10)
    cmds.setAttr(f"{place2d}.repeatV", 10)
    cmds.setAttr(f"{checker_tex}.color1", 0.2, 0.2, 0.2, type="double3")
    cmds.setAttr(f"{checker_tex}.color2", 0.12, 0.12, 0.12, type="double3")

    checker_ramp = cmds.duplicate(ramp, name="checkerTransparencyRamp")[0]
    cmds.connectAttr(f"{checker_ramp}.outColor", f"{checker_mat}.transparency", force=True)

    key_shape = cmds.spotLight(name="keyLight")
    key = cmds.listRelatives(key_shape, parent=True, fullPath=True)[0]
    cmds.setAttr(f"{key}.translate", 175, 758, 638, type="double3")
    cmds.setAttr(f"{key}.rotate", -15, 50, 62, type="double3")
    cmds.setAttr(f"{key_shape}.intensity", 1)
    cmds.setAttr(f"{key_shape}.penumbraAngle", 10)
    cmds.setAttr(f"{key_shape}.coneAngle", 55)
    cmds.setAttr(f"{key_shape}.shadowColor", 0.1, 0.1, 0.1, type="double3")
    cmds.setAttr(f"{key_shape}.useDepthMapShadows", 1)
    cmds.setAttr(f"{key_shape}.dmapResolution", 2048)
    cmds.setAttr(f"{key_shape}.dmapFilterSize", 5)

    fill_shape = cmds.directionalLight(name="fillLight")
    fill = cmds.listRelatives(fill_shape, parent=True, fullPath=True)[0]
    cmds.setAttr(f"{fill}.rotate", -30, -30, 35, type="double3")
    cmds.setAttr(f"{fill_shape}.useRayTraceShadows", 0)

    rim_shape = cmds.directionalLight(name="rimLight")
    rim = cmds.listRelatives(rim_shape, parent=True, fullPath=True)[0]
    cmds.setAttr(f"{rim}.rotate", -135, 5, -110, type="double3")
    cmds.setAttr(f"{rim_shape}.intensity", 1.1)
    cmds.setAttr(f"{rim_shape}.useRayTraceShadows", 0)

    amb_shape = cmds.ambientLight(name="ambLight")
    amb = cmds.listRelatives(amb_shape, parent=True, fullPath=True)[0]
    cmds.setAttr(f"{amb}.intensity", 0.2)
    cmds.setAttr(f"{amb_shape}.useRayTraceShadows", 0)

    lights_grp = cmds.group([key, fill, rim, amb], name="lights_Grp")

    root = cmds.group([lights_grp, floor, floor_checker], name="FloorAndLights_Grp")
    cmds.setAttr(f"{root}.overrideEnabled", True)
    cmds.setAttr(f"{root}.overrideDisplayType", 2)
    cmds.setAttr(f"{root}.useOutlinerColor", True)
    cmds.setAttr(f"{root}.outlinerColor", 60, 0, 0, type="double3")
    cmds.select(clear=True)

    if not cmds.attributeQuery("useChecker", node=root, exists=True):
        cmds.addAttr(root, ln="useChecker", at="bool", dv=0, k=True)
    if not cmds.attributeQuery("checkerTiling", node=root, exists=True):
        cmds.addAttr(root, ln="checkerTiling", at="float", dv=10, k=True, min=1, max=100)
    if not cmds.attributeQuery("floorSize", node=root, exists=True):
        cmds.addAttr(root, ln="floorSize", at="float", dv=1, k=True, min=1, max=10000)

    cmds.connectAttr(f"{root}.useChecker", f"{floor_checker}.visibility", force=True)
    rev = cmds.createNode("reverse", name="floorVisReverse")
    cmds.connectAttr(f"{root}.useChecker", f"{rev}.inputX")
    cmds.connectAttr(f"{rev}.outputX", f"{floor}.visibility", force=True)

    cmds.connectAttr(f"{root}.checkerTiling", f"{place2d}.repeatU", force=True)
    cmds.connectAttr(f"{root}.checkerTiling", f"{place2d}.repeatV", force=True)

    scale_md = cmds.createNode("multiplyDivide", name="floorScale_MD")
    cmds.connectAttr(f"{root}.floorSize", f"{scale_md}.input1X", force=True)
    cmds.connectAttr(f"{root}.floorSize", f"{scale_md}.input1Y", force=True)
    cmds.connectAttr(f"{scale_md}.outputX", f"{floor}.scaleX", force=True)
    cmds.connectAttr(f"{scale_md}.outputY", f"{floor}.scaleZ", force=True)
    cmds.connectAttr(f"{scale_md}.outputX", f"{floor_checker}.scaleX", force=True)
    cmds.connectAttr(f"{scale_md}.outputY", f"{floor_checker}.scaleZ", force=True)

    for panel in cmds.getPanel(all=True):
        if "modelPanel" in panel:
            cmds.modelEditor(panel, e=True, displayLights="all")
            cmds.modelEditor(panel, e=True, displayAppearance="smoothShaded")
            cmds.modelEditor(panel, e=True, displayTextures=True)
            cmds.modelEditor(panel, e=True, grid=False)
            cmds.modelEditor(panel, e=True, shadows=True)
            cmds.modelEditor(panel, e=True, twoSidedLighting=True)
            cmds.modelEditor(panel, e=True, lights=False)

    cmds.setAttr("hardwareRenderingGlobals.ssaoEnable", 1)
    cmds.setAttr("hardwareRenderingGlobals.multiSampleEnable", 1)
    cmds.setAttr("hardwareRenderingGlobals.alphaCutPrepass", 1)

    for cam in cmds.ls(type="camera"):
        cmds.setAttr(f"{cam}.nearClipPlane", 1)
        cmds.setAttr(f"{cam}.farClipPlane", 100000)


def store_name(name_input_widget):
    """Stores the folder name from the UI input field into an optionVar and executes the skin saving script."""
    folder_name = name_input_widget.text() if hasattr(name_input_widget, "text") else ""
    if not folder_name:
        cmds.warning("Please select or enter a folder name for the skinning data.")
        return
    cmds.optionVar(sv=("storedName", folder_name))
    print(f"Folder name '{folder_name}' stored.")
    execute_custom_script(folder_name)

def export_guide_template_to_workdir(name_input_widget=None):
    """Export the scene's guide template (.sgt) into <workdir>/data/guide."""
    from mgear.shifter import io as shifter_io

    base_path = mgear_customstep_path or get_mgear_customstep_path()
    if not base_path:
        cmds.warning("MGEAR_SHIFTER_CUSTOMSTEP_PATH is not set. Use 'Set Maya.env' first.")
        return

    folder_name = ""
    if name_input_widget is not None and hasattr(name_input_widget, "text"):
        folder_name = name_input_widget.text().strip()
    if not folder_name and cmds.optionVar(exists="storedName"):
        folder_name = str(cmds.optionVar(query="storedName")).strip()
    if not folder_name:
        cmds.warning("Please select a Data Centric folder first.")
        return

    guide_node = "guide"
    if not cmds.objExists(guide_node):
        cmds.warning("Guide not found in the scene. Please ensure 'guide' exists before exporting.")
        return

    rig_name = ""
    if cmds.attributeQuery("rig_name", node=guide_node, exists=True):
        rig_name = (cmds.getAttr(f"{guide_node}.rig_name") or "").strip()
    file_name = f"{rig_name}.sgt" if rig_name else "guide.sgt"

    guide_dir = os.path.join(base_path, folder_name, "data", "guide")
    os.makedirs(guide_dir, exist_ok=True)
    final_path = os.path.join(guide_dir, file_name)

    prev_selection = cmds.ls(selection=True) or []
    try:
        cmds.select(guide_node, replace=True)
        shifter_io.export_guide_template(filePath=final_path)
    finally:
        if prev_selection:
            existing = [obj for obj in prev_selection if cmds.objExists(obj)]
            if existing:
                cmds.select(existing, replace=True)
            else:
                cmds.select(clear=True)
        else:
            cmds.select(clear=True)

    print(f"Exported guide template to: {final_path}")
    cmds.inViewMessage(
        amg=f"Guide template exported to <hl>{final_path}</hl>",
        pos="botCenter",
        fade=True,
    )


def toggle_visibility(object_name):
    """Toggles visibility for a Maya object."""
    if not cmds.objExists(object_name):
        print(f"Warning:'{object_name}' does not exist.")
        return
    try:
        current = bool(cmds.getAttr(f"{object_name}.visibility"))
    except Exception:
        print(f"Warning:'{object_name}' does not have a visibility attribute.")
        return
    new_state = not current
    cmds.setAttr(f"{object_name}.visibility", new_state)
    state_str = "visible" if new_state else "hidden"
    print(f"'{object_name}' is now {state_str}.")

def guide_visibility():
    toggle_visibility("guide")

def braveRabbitSkinning():
    import maya.mel as mel
    mel.eval('brSmoothWeightsToolCtx;')

def settings():
    from mgear.shifter import guide_manager
    guide_manager.inspect_settings(0)

def duplicatecomponent():
    from mgear.shifter import guide_manager
    guide_manager.duplicate(False)

def duplicatecomponentsym():
    from mgear.shifter import guide_manager
    guide_manager.duplicate(True)

def increment_build_counter():
    """Increments (or creates) the build_counter attribute on the guide node and prints the running total."""
    guide = "guide"
    if not cmds.objExists(guide):
        return

    if not cmds.attributeQuery("build_counter", node=guide, exists=True):
        cmds.addAttr(guide, ln="build_counter", at="long", dv=0)

    current = cmds.getAttr(f"{guide}.build_counter")
    new_count = current + 1
    cmds.setAttr(f"{guide}.build_counter", new_count)
    print(f"Rig build count: {new_count}")
    cmds.inViewMessage(
        amg=f"Rig build <hl>#{new_count}</hl>",
        pos="topCenter",
        fade=True
    )


def build_rig_from_guide():
    set_Guidename = 'guide'

    if not cmds.objExists(set_Guidename):
        cmds.warning("Guide not found in the scene. Please ensure a guide exists before building the rig.")
        return

    rig_name = cmds.getAttr(f"{set_Guidename}.rig_name")

    if cmds.objExists(rig_name):
        cmds.delete(rig_name)
        print(f"Existing rig '{rig_name}' deleted.")

    cmds.setAttr(f"{set_Guidename}.visibility", 0)
    cmds.select(clear=True)
    cmds.select(cmds.sets(set_Guidename, q=True), add=True)
    guide_manager.build_from_selection()

    increment_build_counter()

    print("Rig built successfully.")

def guideManager(*args):
    from mgear.shifter import guide_manager_gui
    guide_manager_gui.show_guide_manager()

def rig_to_guide():
    set_Guidename = "guide"
    if not cmds.objExists(set_Guidename):
        print(f"Warning: '{set_Guidename}' does not exist.")
        return
    if cmds.attributeQuery("rig_name", node=set_Guidename, exists=True):
        rig_name = cmds.getAttr(set_Guidename + ".rig_name")
    else:
        print(f"Warning: Attribute 'rig_name' does not exist on '{set_Guidename}'.")
        return
    if rig_name and cmds.objExists(rig_name):
        cmds.delete(rig_name)
        print(f"Rig '{rig_name}' deleted successfully.")
    else:
        print(f"No rig named '{rig_name}' found to delete.")
    cmds.setAttr(set_Guidename + ".visibility", 1)
    print(f"Guide '{set_Guidename}' is now visible.")

def extract_controls():
    guide_name = "guide"
    if not cmds.objExists(guide_name):
        print(f"Warning: '{guide_name}' does not exist.")
        return
    if cmds.attributeQuery("rig_name", node=guide_name, exists=True):
        rig = cmds.getAttr(guide_name + ".rig_name")
    else:
        print(f"Warning: Attribute 'rig_name' does not exist on '{guide_name}'.")
        return
    set_name = rig + "_controllers_grp"
    if not cmds.objExists(set_name):
        print(f"Set '{set_name}' does not exist.")
        return
    members = cmds.sets(set_name, q=True)
    if members:
        cmds.select(clear=True)
        cmds.select(members, add=True)
    guide_manager.extract_controls()
    print("Control extraction executed successfully.")

def animPickerLoad(*args):
    anim_picker.load(False, False)

def animPickerEdit(*args):
    anim_picker.load(True, False)

def symControl(*args):
    from mgear.rigbits import mirror_controls
    mirror_controls.show()

def symSelectedControl(*args):
    from mgear.rigbits import mirror_controls
    mirror_ctrl = mirror_controls.MirrorController()
    mirror_ctrl.mirror_selection()

def selectShape():
    shapes = []
    for obj in cmds.ls(selection=True, long=True):
        obj_shapes = cmds.listRelatives(obj, shapes=True, fullPath=True) or []
        shapes.extend(obj_shapes)
    cmds.select(shapes)

def mirror_skin_weights_selected():
    sel = cmds.ls(selection=True)
    if not sel:
        cmds.warning("Please select a skinned mesh to mirror skin weights.")
        return
    try:
        cmds.MirrorSkinWeights()
        print("MirrorSkinWeights executed successfully.")
    except Exception as e:
        cmds.warning(f"Failed to mirror skin weights: {e}")

def rbfManager():
    from mgear.rigbits.rbf_manager2 import rbf_manager_ui
    rbf_manager_ui.show()

# ---------------------------
# Skin export
# ---------------------------
def execute_custom_script(folder):
    import mgear.core.skin as skin
    import maya.cmds as cmds

    group_name = 'geometry'
    geometries = cmds.listRelatives(group_name, c=True, allDescendents=True, type='transform')
    if geometries:
        cmds.select(geometries)
    else:
        print("No geometries found in the group.")

    base_path = mgear_customstep_path
    if not base_path.endswith("\\") and not folder.startswith("\\"):
        base_path += "\\"

    suffix = r"\data\skin\skin.gSkinPack"
    final_path = base_path + folder + suffix

    print("Final Path:", final_path)
    skin.exportSkinPack(final_path)

def execute_custom_script_as():
    """Save Skinning As — lets the user pick any destination folder via a
    file dialog, then exports the skin pack there as skin.gSkinPack."""
    import mgear.core.skin as skin

    result = cmds.fileDialog2(
        dialogStyle=get_dialog_style(),
        fileMode=3,
        caption="Save Skinning As - Select Destination Folder",
        okCaption="Save Here"
    )
    if not result:
        return

    destination_folder = result[0]
    final_path = os.path.join(destination_folder, "skin.gSkinPack")

    group_name = "geometry"
    geometries = cmds.listRelatives(group_name, c=True, allDescendents=True, type="transform")
    if geometries:
        cmds.select(geometries)
    else:
        print("No geometries found in the group.")

    print("Save Skinning As - path:", final_path)
    skin.exportSkinPack(final_path)
    cmds.inViewMessage(
        amg=f"Skin pack saved to <hl>{destination_folder}</hl>",
        pos="botCenter",
        fade=True
    )


def open_help_doc():
    """Open the local HELP.html documentation in the default web browser."""
    help_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HELP.html")
    if not os.path.isfile(help_path):
        cmds.warning(f"Help file not found: {help_path}")
        return
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(help_path))

def store_rom():
    set_Guidename = 'guide'
    rig_name = cmds.getAttr(set_Guidename + ".rig_name")
    controllerSet = rig_name + "_controllers_grp"
    grp = controllerSet
    if not cmds.objExists(grp):
        cmds.warning(f"{grp} does not exist.")
        return

    members = []
    if cmds.nodeType(grp) == "objectSet":
        members = cmds.sets(grp, q=True) or []
    else:
        members = cmds.listRelatives(grp, ad=True, type="transform") or []

    if not members:
        cmds.warning("No members found in controllers_grp.")
        return

    start = int(cmds.playbackOptions(q=True, min=True))
    end   = int(cmds.playbackOptions(q=True, max=True))

    stored = {}

    for obj in members:
        attrs = cmds.listAttr(obj, k=True) or []
        keys = {}
        for attr in attrs:
            plug = f"{obj}.{attr}"
            times = cmds.keyframe(plug, q=True, time=(start, end))
            values = cmds.keyframe(plug, q=True, time=(start, end), valueChange=True)
            if times and values:
                keys[plug] = list(zip(times, values))
        if keys:
            stored[obj] = keys

    if not stored:
        cmds.warning("No animation found in the timeline for controllers_grp.")
        return

    if cmds.optionVar(exists="AnimBackup"):
        cmds.optionVar(remove="AnimBackup")
    cmds.optionVar(sv=("AnimBackup", str(stored)))

    print("Stored animation keys:")
    for obj, data in stored.items():
        print(f"  {obj}: {len(data)} attrs")

def restore_rom():
    if not cmds.optionVar(exists="AnimBackup"):
        cmds.warning("No stored animation found.")
        return

    stored = ast.literal_eval(cmds.optionVar(q="AnimBackup"))

    for obj, keys in stored.items():
        if not cmds.objExists(obj):
            continue
        for plug, key_data in keys.items():
            if not cmds.objExists(plug.split('.')[0]):
                continue
            for t, v in key_data:
                cmds.setKeyframe(plug, time=t, value=v)

    print("Animation restored.")

# ---------------------------
# UI
# ---------------------------

TOOL_OBJECT_NAME = "mGearRiggingToolkit"
WORKSPACE_NAME = "mGearToolWorkspace"
TOOL_LABEL = "mGear Rigging Toolkit"
WINDOW_GEOMETRY_OPTIONVAR = "mGearRiggingToolkit_windowGeometry"
DEFAULT_WIN_WIDTH = 350
DEFAULT_WIN_HEIGHT = 1310

_EVENT_MOVE = QtCore.QEvent.Type.Move if PYSIDE_VERSION == 6 else QtCore.QEvent.Move
_EVENT_RESIZE = QtCore.QEvent.Type.Resize if PYSIDE_VERSION == 6 else QtCore.QEvent.Resize
_EVENT_HIDE = QtCore.QEvent.Type.Hide if PYSIDE_VERSION == 6 else QtCore.QEvent.Hide
_EVENT_CLOSE = QtCore.QEvent.Type.Close if PYSIDE_VERSION == 6 else QtCore.QEvent.Close
_EVENT_PARENT_CHANGE = QtCore.QEvent.Type.ParentChange if PYSIDE_VERSION == 6 else QtCore.QEvent.ParentChange


def get_maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QMainWindow)

def safe_icon(path):
    return QtGui.QIcon(path) if os.path.exists(path) else QtGui.QIcon()


# ------------------------------------------------------
# Window Position & Size Persistence
# ------------------------------------------------------

def _get_workspace_widget():
    """Return the Qt widget for the workspaceControl, or None."""
    if not cmds.workspaceControl(WORKSPACE_NAME, exists=True):
        return None
    try:
        workspace_ptr = omui.MQtUtil.findControl(WORKSPACE_NAME)
        if not workspace_ptr:
            return None
        return wrapInstance(int(workspace_ptr), QtWidgets.QWidget)
    except Exception:
        return None


def _get_floating_window():
    """Return the top-level Qt window for the workspaceControl if it exists and is floating."""
    if not cmds.workspaceControl(WORKSPACE_NAME, exists=True):
        return None
    try:
        if not cmds.workspaceControl(WORKSPACE_NAME, q=True, floating=True):
            return None
    except Exception:
        return None

    workspace_widget = _get_workspace_widget()
    if workspace_widget is None:
        return None

    try:
        top_win = workspace_widget.window()
        maya_main = get_maya_main_window()
    except Exception:
        return None

    if top_win is None or top_win is maya_main:
        return None

    return top_win


def _clamp_position_to_screens(x, y, width, height):
    """Ensure the window's title bar is visible on at least one connected screen."""
    screens = QtWidgets.QApplication.screens()
    if not screens:
        return x, y

    probe_x = x + min(max(width // 2, 40), 120)
    probe_y = y + 15
    probe_pt = QtCore.QPoint(probe_x, probe_y)

    for scr in screens:
        if scr.availableGeometry().contains(probe_pt):
            return x, y

    primary = QtWidgets.QApplication.primaryScreen()
    rect = primary.availableGeometry() if primary else screens[0].availableGeometry()
    clamped_x = max(rect.left(), min(x, rect.right() - min(width, rect.width())))
    clamped_y = max(rect.top(), min(y, rect.bottom() - min(height, rect.height())))
    return clamped_x, clamped_y


def save_window_geometry():
    """Persist the floating workspaceControl's screen position and size to Maya optionVars."""
    top_win = _get_floating_window()
    if top_win is None:
        return

    try:
        if top_win.isMinimized():
            return
        pos = top_win.pos()
        x, y = int(pos.x()), int(pos.y())
        w = int(cmds.workspaceControl(WORKSPACE_NAME, q=True, width=True))
        h = int(cmds.workspaceControl(WORKSPACE_NAME, q=True, height=True))
        if w < 100 or h < 50:
            w = int(top_win.width())
            h = int(top_win.height())
    except Exception:
        return

    if w < 100 or h < 50:
        return

    cmds.optionVar(sv=(WINDOW_GEOMETRY_OPTIONVAR, f"{x},{y},{w},{h}"))


def load_window_geometry():
    """Read saved (x, y, width, height) from Maya optionVars, or return None."""
    if not cmds.optionVar(exists=WINDOW_GEOMETRY_OPTIONVAR):
        return None

    raw = cmds.optionVar(q=WINDOW_GEOMETRY_OPTIONVAR)
    try:
        parts = [int(p.strip()) for p in str(raw).split(",")]
        if len(parts) != 4:
            return None
        x, y, w, h = parts
        w = max(w, DEFAULT_WIN_WIDTH)
        h = max(h, 150)
        return x, y, w, h
    except Exception:
        return None


def _on_workspace_closed(*args):
    save_window_geometry()


def _apply_window_geometry(geometry, ui_widget=None, attempt=0):
    """Apply saved (x, y, w, h) — or default size if none saved — to the floating workspaceControl."""
    if not cmds.workspaceControl(WORKSPACE_NAME, exists=True):
        return

    try:
        is_floating = cmds.workspaceControl(WORKSPACE_NAME, q=True, floating=True)
    except Exception:
        return

    if not is_floating:
        return

    top_win = _get_floating_window()
    if top_win is None:
        if attempt < 15:
            QtCore.QTimer.singleShot(25, lambda: _apply_window_geometry(geometry, ui_widget, attempt + 1))
        return

    try:
        if geometry is not None:
            x, y, w, h = geometry
            x, y = _clamp_position_to_screens(x, y, w, h)
            cmds.workspaceControl(WORKSPACE_NAME, e=True, resizeWidth=w, resizeHeight=h)
            top_win.move(x, y)
        else:
            cmds.workspaceControl(
                WORKSPACE_NAME,
                e=True,
                resizeWidth=DEFAULT_WIN_WIDTH,
                resizeHeight=DEFAULT_WIN_HEIGHT
            )
    except Exception:
        pass


def _schedule_geometry_restore(geometry, ui_widget):
    """Apply window geometry immediately and after Maya's initial layout pass, then enable tracking."""
    def _finish():
        _apply_window_geometry(geometry, ui_widget)
        if ui_widget is not None:
            QtCore.QTimer.singleShot(50, ui_widget.enable_geometry_tracking)

    _apply_window_geometry(geometry, ui_widget)
    QtCore.QTimer.singleShot(0, lambda: _apply_window_geometry(geometry, ui_widget))
    QtCore.QTimer.singleShot(100, _finish)

# ------------------------------------------------------
# Rig Version Attribute Handling
# ------------------------------------------------------

DEFAULT_RIG_VERSION = "1.0"

def get_rig_version():
    """Reads version from guide.comments attribute.
    If the attribute is empty or missing, seeds it with DEFAULT_RIG_VERSION
    and returns that value so the UI field is always populated on open.
    """
    if cmds.objExists("guide"):
        if not cmds.attributeQuery("comments", node="guide", exists=True):
            cmds.addAttr("guide", ln="comments", dt="string")

        try:
            value = cmds.getAttr("guide.comments")
        except Exception:
            value = None

        if value and str(value).strip():
            return str(value).strip()

        try:
            cmds.setAttr("guide.comments", DEFAULT_RIG_VERSION, type="string")
            print("Rig version initialised to:", DEFAULT_RIG_VERSION)
        except Exception as e:
            cmds.warning("Could not initialise rig version: {}".format(e))

        return DEFAULT_RIG_VERSION

    return DEFAULT_RIG_VERSION


def set_rig_version(value):
    """Writes the version string into guide.comments attribute."""
    if not cmds.objExists("guide"):
        cmds.warning("Guide not found - cannot set rig version.")
        return

    if not cmds.attributeQuery("comments", node="guide", exists=True):
        cmds.addAttr("guide", ln="comments", dt="string")

    try:
        cmds.setAttr("guide.comments", value, type="string")
        print("Rig version updated:", value)
    except Exception as e:
        cmds.warning("Failed to set rig version: {}".format(e))


class mGearToolUI(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(mGearToolUI, self).__init__(parent)
        self.setObjectName(TOOL_OBJECT_NAME)
        self.setWindowTitle(TOOL_LABEL)
        self.resize(350, 1290)
        self.setMinimumSize(350, 50)
        self.setMaximumSize(350, 16777215)
        self.setStyleSheet(self.load_styles())

        self._ready_to_save = False
        self._tracked_window = None
        self._tracked_workspace = None
        self._save_timer = QtCore.QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(150)
        self._save_timer.timeout.connect(self._flush_saved_geometry)

        self.build_ui()

    def refresh_state(self):
        """Sync dynamic UI fields with the current Maya scene and optionVars."""
        self.version_input.setText(get_rig_version())
        if cmds.optionVar(exists="storedName"):
            self.selected_folder_label.setText(cmds.optionVar(query="storedName"))

    def enable_geometry_tracking(self):
        """Start persisting floating window moves and resizes after initial layout settles."""
        try:
            self.attach_window_tracker()
            self._ready_to_save = True
        except RuntimeError:
            pass

    def attach_window_tracker(self):
        """Attach event filters to track floating window moves/resizes and dock state changes."""
        workspace_widget = _get_workspace_widget()
        if workspace_widget is not None and workspace_widget is not self._tracked_workspace:
            if self._tracked_workspace is not None:
                try:
                    self._tracked_workspace.removeEventFilter(self)
                except RuntimeError:
                    pass
            try:
                workspace_widget.installEventFilter(self)
                self._tracked_workspace = workspace_widget
            except RuntimeError:
                self._tracked_workspace = None

        top_win = _get_floating_window()
        if top_win is not self._tracked_window:
            if self._tracked_window is not None:
                try:
                    self._tracked_window.removeEventFilter(self)
                except RuntimeError:
                    pass
            if top_win is not None:
                try:
                    top_win.installEventFilter(self)
                    self._tracked_window = top_win
                except RuntimeError:
                    self._tracked_window = None
            else:
                self._tracked_window = None

    def _detach_window_tracker(self):
        self._save_timer.stop()
        if self._tracked_window is not None:
            try:
                self._tracked_window.removeEventFilter(self)
            except RuntimeError:
                pass
            self._tracked_window = None
        if self._tracked_workspace is not None:
            try:
                self._tracked_workspace.removeEventFilter(self)
            except RuntimeError:
                pass
            self._tracked_workspace = None

    def _flush_saved_geometry(self):
        self._save_timer.stop()
        if self._ready_to_save:
            save_window_geometry()

    def eventFilter(self, obj, event):
        event_type = event.type()
        if obj is self._tracked_workspace and event_type == _EVENT_PARENT_CHANGE:
            QtCore.QTimer.singleShot(0, self.attach_window_tracker)
        elif obj is self._tracked_window:
            if event_type in (_EVENT_MOVE, _EVENT_RESIZE):
                if self._ready_to_save:
                    try:
                        if self._tracked_window.isVisible():
                            self._save_timer.start()
                    except RuntimeError:
                        self._tracked_window = None
            elif event_type in (_EVENT_HIDE, _EVENT_CLOSE):
                if self._ready_to_save:
                    self._flush_saved_geometry()
        return super(mGearToolUI, self).eventFilter(obj, event)

    def hideEvent(self, event):
        if self._ready_to_save:
            self._flush_saved_geometry()
        super(mGearToolUI, self).hideEvent(event)

    def closeEvent(self, event):
        if self._ready_to_save:
            self._flush_saved_geometry()
        self._detach_window_tracker()
        super(mGearToolUI, self).closeEvent(event)

    def open_folder_picker(self):

        class FolderDialog(QtWidgets.QDialog):
            def __init__(self, parent=None):
                super(FolderDialog, self).__init__(parent)
                self.setWindowTitle("Select Data Centric Folder")
                self.setMinimumWidth(350)
                self.setMinimumSize(350, 850)

                layout = QtWidgets.QVBoxLayout(self)

                self.list = QtWidgets.QListWidget()
                layout.addWidget(self.list)

                base = mgear_customstep_path
                if base and os.path.exists(base):
                    folders = [f for f in os.listdir(base) if os.path.isdir(os.path.join(base, f))]
                    for f in folders:
                        self.list.addItem(f)

                create_btn = QtWidgets.QPushButton("+ Create Project Folder")
                create_btn.setStyleSheet("background:#69a47f; color:#000; font-weight:bold;")
                create_btn.clicked.connect(self.create_project_folder)
                layout.addWidget(create_btn)

                btn_row = QtWidgets.QHBoxLayout()
                ok_btn = QtWidgets.QPushButton("OK")
                cancel_btn = QtWidgets.QPushButton("Cancel")
                ok_btn.clicked.connect(self.accept)
                cancel_btn.clicked.connect(self.reject)
                btn_row.addWidget(ok_btn)
                btn_row.addWidget(cancel_btn)
                layout.addLayout(btn_row)

            def create_project_folder(self):
                project_path = cmds.workspace(q=True, rootDirectory=True)
                project_name = os.path.basename(os.path.normpath(project_path))

                folder = os.path.join(mgear_customstep_path, project_name)
                subfolders = ["data", "data/skin", "data/rbf", "data/facial", "scripts", "scripts/pre", "scripts/post", "data/visibility", "data/guide"]

                if not os.path.exists(folder):
                    os.makedirs(folder)

                for sub in subfolders:
                    os.makedirs(os.path.join(folder, sub.replace("/", os.sep)), exist_ok=True)

                self.list.addItem(project_name)

                if PYSIDE_VERSION == 6:
                    items = self.list.findItems(project_name, QtCore.Qt.MatchFlag.MatchExactly)
                else:
                    items = self.list.findItems(project_name, QtCore.Qt.MatchExactly)

                if items:
                    self.list.setCurrentItem(items[0])

                cmds.inViewMessage(amg=f"<hl>Created</hl> {project_name}", pos="botCenter", fade=1)

            def selected(self):
                item = self.list.currentItem()
                return item.text() if item else None

        dlg = FolderDialog(self)
        if dlg.exec_():
            folder = dlg.selected()
            if folder:
                cmds.optionVar(sv=("storedName", folder))
                self.selected_folder_label.setText(folder)
                print("Selected Data Centric folder:", folder)


    def rig_to_guide_wrapper(self):
        extract_checked = bool(self.extract_before_rig_to_guide.isChecked())
        rom_checked = bool(self.preserve_rom.isChecked())
        save_skin = bool(self.save_skinning_before.isChecked())

        if save_skin:
            print("Saving skinning before Rig to Guide...")
            store_name(self.selected_folder_label)

        if rom_checked:
            print("Storing ROM before Rig to Guide...")
            store_rom()

        if extract_checked:
            print("Extract Controls before Rig to Guide enabled.")
            extract_controls()
        else:
            print("Skipping Extract Controls (checkbox off).")

        rig_to_guide()


    def build_rig_from_guide_wrapper(self):
        extract_checked = bool(self.extract_before_rig_to_guide.isChecked())
        rom_checked = bool(self.preserve_rom.isChecked())
        save_skin = bool(self.save_skinning_before.isChecked())

        if save_skin:
            print("Saving skinning before Build Rig...")
            store_name(self.selected_folder_label)

        if rom_checked:
            print("Storing ROM before Build Rig...")
            store_rom()

        if extract_checked:
            print("Extract Controls before Build Rig enabled.")
            extract_controls()
        else:
            print("Skipping Extract Controls (checkbox off).")

        build_rig_from_guide()

        if rom_checked:
            print("Restoring ROM after Build Rig...")
            restore_rom()


    def build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)

        # --- LOGO ---
        logo_path = os.path.join(mgear_paths[0], "mgear_logo.png") if mgear_paths else ""
        if os.path.exists(logo_path):
            logo_label = QtWidgets.QLabel()
            pixmap = QtGui.QPixmap(logo_path)
            logo_label.setPixmap(pixmap.scaled(350, 120, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation))
            logo_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(logo_label)

        # --- TITLE ---
        title = QtWidgets.QLabel("Rigging Toolkit")
        title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 16px; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(title)

        # --- RIG VERSION FIELD ---
        version_row = QtWidgets.QHBoxLayout()
        version_label = QtWidgets.QLabel("Rig Version:")
        version_label.setStyleSheet("""
            background-color: #3c3c3c;
            color: #cccccc;
            font-weight: bold;
            font-size: 11px;
        """)

        self.version_input = QtWidgets.QLineEdit()
        self.version_input.setFixedWidth(80)
        self.version_input.setPlaceholderText("1.0")
        self.version_input.setStyleSheet("""
            QLineEdit {
                background-color: #3d503f;
                color: #e0ffe8;
                font-weight: bold;
                font-size: 12px;
                border: 1px solid #69a47f;
                border-radius: 4px;
                padding: 2px 4px;
            }
            QLineEdit:focus {
                background-color: #446b4f;
                border: 1px solid #98ffbf;
            }
        """)

        current_version = get_rig_version()
        self.version_input.setText(current_version)

        self.version_input.editingFinished.connect(
            lambda: set_rig_version(self.version_input.text())
        )

        version_row.addWidget(version_label)
        version_row.addWidget(self.version_input)
        version_row.addStretch(1)
        layout.addLayout(version_row)

        # --- TOP PANEL ---
        top_panel = QtWidgets.QWidget()
        top_layout = QtWidgets.QVBoxLayout(top_panel)
        top_layout.setContentsMargins(4, 2, 4, 2)
        top_layout.setSpacing(6)

        row1 = QtWidgets.QHBoxLayout()
        label = QtWidgets.QLabel("Data Centric Folder:")
        label.setStyleSheet("font-weight: bold;")
        row1.addWidget(label)
        row1.addStretch(1)

        self.select_folder_btn = QtWidgets.QPushButton("Select Folder")
        self.select_folder_btn.setMinimumWidth(120)
        self.select_folder_btn.setStyleSheet("background-color:#69a47f; font-weight:bold; color:#000;")
        self.select_folder_btn.clicked.connect(self.open_folder_picker)
        row1.addWidget(self.select_folder_btn)

        self.env_button = QtWidgets.QPushButton("Set Maya.env")
        self.env_button.setMinimumWidth(80)
        self.env_button.setStyleSheet("background-color:#888; font-weight:bold; color:#000;")
        self.env_button.clicked.connect(lambda *_: set_customstep_env())
        row1.addWidget(self.env_button)
        top_layout.addLayout(row1)

        row2 = QtWidgets.QHBoxLayout()
        selected_label_title = QtWidgets.QLabel("Active Data Folder:")
        selected_label_title.setStyleSheet("font-weight: normal;")
        row2.addWidget(selected_label_title)
        self.selected_folder_label = QtWidgets.QLabel("")
        self.selected_folder_label.setStyleSheet("font-size:11px; color:#ffcb14;")
        if cmds.optionVar(exists="storedName"):
            self.selected_folder_label.setText(cmds.optionVar(query="storedName"))
        row2.addWidget(self.selected_folder_label)
        row2.addStretch(1)
        top_layout.addLayout(row2)

        row3 = QtWidgets.QHBoxLayout()
        self.extract_before_rig_to_guide = QtWidgets.QCheckBox("Extract Controls")
        self.extract_before_rig_to_guide.setToolTip("If enabled, controls will be extracted first before building the rig from guide.")
        if cmds.optionVar(exists="extractBeforeRigToGuide"):
            self.extract_before_rig_to_guide.setChecked(cmds.optionVar(query="extractBeforeRigToGuide"))
        self.extract_before_rig_to_guide.stateChanged.connect(lambda state: cmds.optionVar(iv=("extractBeforeRigToGuide", int(state))))
        row3.addWidget(self.extract_before_rig_to_guide)

        self.preserve_rom = QtWidgets.QCheckBox("Preserve ROM")
        self.preserve_rom.setToolTip("If enabled, stores animation ROM before rebuild and restores it after.")
        if cmds.optionVar(exists="preserveROM"):
            self.preserve_rom.setChecked(cmds.optionVar(query="preserveROM"))
        self.preserve_rom.stateChanged.connect(lambda state: cmds.optionVar(iv=("preserveROM", int(state))))
        row3.addWidget(self.preserve_rom)

        self.save_skinning_before = QtWidgets.QCheckBox("Save Skinning")
        self.save_skinning_before.setToolTip("If enabled, saves skinning automatically before building or reversing to guide.")
        if cmds.optionVar(exists="saveSkinningBefore"):
            self.save_skinning_before.setChecked(cmds.optionVar(query="saveSkinningBefore"))
        self.save_skinning_before.stateChanged.connect(
            lambda state: cmds.optionVar(iv=("saveSkinningBefore", int(state)))
        )
        row3.addWidget(self.save_skinning_before)
        row3.addStretch(1)
        top_layout.addLayout(row3)

        layout.addWidget(top_panel)

        # --- BUTTON PANEL (scrollable) ---
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        button_container = QtWidgets.QWidget()
        btn_layout = QtWidgets.QVBoxLayout(button_container)
        btn_layout.setSpacing(2)
        btn_layout.setContentsMargins(2, 2, 2, 2)

        class CollapsibleSection(QtWidgets.QWidget):
            def __init__(self, title, parent=None):
                super().__init__(parent)
                self.title = title

                self.toggle_button = QtWidgets.QToolButton(text=title, checkable=True)
                self.toggle_button.setStyleSheet("""
                    QToolButton {
                        background-color: #333;
                        color: #b0e5c4;
                        font-weight: bold;
                        border: none;
                        padding: 4px;
                        text-align: left;
                    }
                    QToolButton:hover {
                        background-color: #444;
                    }
                """)
                self.toggle_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.toggle_button.clicked.connect(self.toggle)

                self.content_area = QtWidgets.QScrollArea()
                self.content_area.setStyleSheet("border: none; background: transparent;")
                self.content_area.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
                self.content_area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)

                self.content_widget = QtWidgets.QWidget()
                self.content_layout = QtWidgets.QVBoxLayout(self.content_widget)
                self.content_layout.setSpacing(2)
                self.content_layout.setContentsMargins(4, 2, 4, 2)
                self.content_area.setWidget(self.content_widget)
                self.content_area.setWidgetResizable(True)

                self.animation = QtCore.QPropertyAnimation(self.content_area, b"maximumHeight")
                self.animation.setDuration(200)

                main_layout = QtWidgets.QVBoxLayout(self)
                main_layout.setSpacing(0)
                main_layout.setContentsMargins(0, 0, 0, 0)
                main_layout.addWidget(self.toggle_button)
                main_layout.addWidget(self.content_area)

                self._expanded_height = 0
                self.load_state()

            def toggle(self):
                checked = self.toggle_button.isChecked()
                self.toggle_button.setArrowType(QtCore.Qt.ArrowType.DownArrow if checked else QtCore.Qt.ArrowType.RightArrow)

                start_value = self.content_area.maximumHeight()
                end_value = self._expanded_height if checked else 0
                self.animation.stop()
                self.animation.setStartValue(start_value)
                self.animation.setEndValue(end_value)
                self.animation.start()

                self.save_state(checked)

            def save_state(self, checked):
                var_name = f"mGearSection_{self.title.replace(' ', '_')}"
                if cmds.optionVar(exists=var_name):
                    cmds.optionVar(remove=var_name)
                cmds.optionVar(iv=(var_name, 1 if checked else 0))

            def load_state(self):
                var_name = f"mGearSection_{self.title.replace(' ', '_')}"
                checked = True
                if cmds.optionVar(exists=var_name):
                    checked = bool(cmds.optionVar(query=var_name))
                self.toggle_button.setChecked(checked)
                self.toggle_button.setArrowType(QtCore.Qt.ArrowType.DownArrow if checked else QtCore.Qt.ArrowType.RightArrow)

        # --- Button sections ---
        sections = {
            "Guides & Rig Build": [
                ("Shifter Guide Manager", "mgear_list.svg", guideManager, "#4a4a4a"),
                ("Toggle Guide Visibility", "mgear_eye.svg", guide_visibility, "#d1d1d1"),
                ("Build Rig from Guide", "mgear_rigBuilder.svg", lambda checked=False, self=self: self.build_rig_from_guide_wrapper(), "#57b72c"),
                ("Rig to Guide", "mgear_x-circle.svg", lambda checked=False, self=self: self.rig_to_guide_wrapper(), "#ac1d1c"),
                ("Export Guide Template", "mgear_save.svg", lambda checked=False, self=self: export_guide_template_to_workdir(self.selected_folder_label), "#4ea72e"),
            ],
            "Controls & Components": [
                ("Extract Controls", "mgear_move.svg", extract_controls, "#badd1e"),
                ("Select Shape", "mgear_tablet.svg", selectShape, "#b4a9a6"),
                ("Component Settings", "mgear_sliders.svg", settings, "#00a4ff"),
                ("Duplicate Component", "mgear_copy.svg", duplicatecomponent, "#32b6ff"),
                ("Duplicate Component Symmetry", "mgear_duplicate_sym.svg", duplicatecomponentsym, "#b2e3ff"),
            ],
            "Mirror Controls": [
                ("Mirror Control Tool", "mgear_square.svg", symControl, "#d33279"),
                ("Mirror Selected Control", "mgear_duplicate_sym.svg", symSelectedControl, "#b4004f"),
            ],
            "Skinning": [
                ("Save Skinning", "mgear_save.svg", lambda: store_name(self.selected_folder_label), "#e999bc"),
                ("Save Skinning As", "mgear_external-link.svg", lambda: execute_custom_script_as(), "#ff9280"),
                ("Skin Weights Mirror", "mgear_activity.svg", mirror_skin_weights_selected, "#500023"),
                ("brSmoothWeights", "mgear_activity.svg", braveRabbitSkinning, "#b528e3"),
            ],
            "Animation / ROM": [
                ("Store animation ROM", "mgear_mocap.svg", store_rom, "#ffcd94"),
                ("Restore animation ROM", "mgear_play.svg", restore_rom, "#ffad60"),
            ],
            "Animpicker": [
                ("Animpicker", "mgear_airplay.svg", animPickerLoad, "#5c70c8"),
                ("Edit Animpicker", "mgear_tablet.svg", animPickerEdit, "#4e435f"),
            ],
            "Utilities": [
                ("Visibility Tool", "mgear_eye.svg", show_visibility_options, "#292b67"),
                ("Combine BindPose Tool", "mgear_target.svg", keep_single_bind_pose, "#a89181"),
                ("RBF Manager", "mgear_tool.svg", rbfManager, "#2e1f1c"),
                ("Geometry Group", "mgear_codepen.svg", put_geometry_in_group, "#4ea72e"),
                ("Host UI Tool", "mgear_bookmark.svg", set_ui_host_from_prompt, "#5f715f"),
                ("Floor and Lights Toggle", "mgear_sunset.svg", floorLightsetup, "#d15e00"),
                ("Validate Duplicate Joint Names", "mgear_alert-octagon.svg", validate_duplicate_joints, "#455e23"),
            ],
            "Publish Rig": [
                ("Publish Rig", "mgear_log-out.svg", lambda: publish_rig("guide"), "#f7cac9"),
            ],
            "Info": [
                ("Help", "mgear_help-circle.svg", open_help_doc, "#5285a6"),
            ],
        }

        for section_name, button_list in sections.items():
            section_widget = CollapsibleSection(section_name)
            for label_text, icon_name, function, bg_color in button_list:
                btn = QtWidgets.QPushButton(label_text)
                icon_base = (mgear_paths[0] if mgear_paths else "")
                btn.setIcon(safe_icon(f"{icon_base}/{icon_name}"))
                btn.setIconSize(QtCore.QSize(int(24 * UI_SCALE), int(22 * UI_SCALE)))
                btn.clicked.connect(function)

                font_color = "#ffffff"
                if label_text in ["Publish Rig", "Build Rig from Guide", "Save Skinning", "Save Skinning As",
                                   "Component Settings", "Duplicate Component Symmetry", "Restore animation ROM",
                                   "Extract Controls", "Store animation ROM", "Select Shape"]:
                    font_color = "#000000"
                elif label_text == "Toggle Guide Visibility":
                    font_color = "#222222"

                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {bg_color};
                        color: {font_color};
                        font-family: 'Roboto';
                        font-size: 12px;
                        font-weight: bold;
                        border-radius: 6px;
                        padding: 2px 4px;
                        text-align: left;
                    }}
                    QPushButton:hover {{
                        background-color: #69a47f;
                    }}
                """)
                btn.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
                btn.setMinimumHeight(24)
                section_widget.content_layout.addWidget(btn)

            section_widget._expanded_height = section_widget.content_widget.sizeHint().height()
            section_widget.content_area.setMaximumHeight(
                section_widget._expanded_height if section_widget.toggle_button.isChecked() else 0
            )
            btn_layout.addWidget(section_widget)

        btn_layout.addStretch()
        button_container.setLayout(btn_layout)
        scroll.setWidget(button_container)
        layout.addWidget(scroll)

        # --- FOOTER ---
        footer = QtWidgets.QLabel()
        footer.setText('<a href="https://milio-serrano.gumroad.com/" style="color:#b0e5c4; text-decoration:none;">© 2026 - Milio Serrano</a>')
        footer.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        footer.setTextFormat(QtCore.Qt.TextFormat.RichText)
        footer.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        footer.setOpenExternalLinks(True)
        layout.addWidget(footer)

    def load_styles(self):
        return """
            QWidget { background-color: #2c2c2c; color: #f0f0f0; }
            QPushButton { background-color: #444; border: none; padding: 8px; color: white; font-weight: bold; text-align: left; }
            QPushButton:hover { background-color: #5a5a5a; }
            QTabBar::tab { background: #3c3c3c; padding: 8px 20px; border: 1px solid #444; color: #ccc; font-weight: bold; }
            QTabBar::tab:selected { background: #2c2c2c; color: white; }
        """

# ---------------------------
# Dockable setup
# ---------------------------

def show_mGear_tool(force_rebuild=False):
    if cmds.workspaceControl(WORKSPACE_NAME, exists=True):
        workspace_widget = _get_workspace_widget()
        existing_child = (
            workspace_widget.findChild(QtWidgets.QWidget, TOOL_OBJECT_NAME)
            if workspace_widget is not None
            else None
        )

        # Reuse the live workspaceControl when it already holds a valid mGearToolUI instance
        if not force_rebuild and isinstance(existing_child, mGearToolUI):
            existing_child.refresh_state()
            was_visible = False
            try:
                was_visible = bool(cmds.workspaceControl(WORKSPACE_NAME, q=True, visible=True))
            except Exception:
                pass

            if was_visible:
                cmds.workspaceControl(WORKSPACE_NAME, e=True, restore=True)
                top_win = _get_floating_window()
                if top_win is not None:
                    top_win.raise_()
                    top_win.activateWindow()
                existing_child.attach_window_tracker()
                return existing_child

            saved_geom = load_window_geometry()
            existing_child._ready_to_save = False
            cmds.workspaceControl(WORKSPACE_NAME, e=True, visible=True, restore=True)
            _schedule_geometry_restore(saved_geom, existing_child)
            top_win = _get_floating_window()
            if top_win is not None:
                top_win.raise_()
                top_win.activateWindow()
            return existing_child

        # Before deleting an active visible window (e.g. rebuild/reload), capture its latest position
        if existing_child is not None:
            try:
                if cmds.workspaceControl(WORKSPACE_NAME, q=True, visible=True):
                    save_window_geometry()
            except Exception:
                pass

        cmds.deleteUI(WORKSPACE_NAME, control=True)

    saved_geom = load_window_geometry()
    init_width = saved_geom[2] if saved_geom else DEFAULT_WIN_WIDTH
    init_height = saved_geom[3] if saved_geom else DEFAULT_WIN_HEIGHT

    cmds.workspaceControl(
        WORKSPACE_NAME,
        label=TOOL_LABEL,
        floating=True,
        initialWidth=init_width,
        initialHeight=init_height,
        widthProperty="fixed",
        minimumWidth=DEFAULT_WIN_WIDTH,
        closeCommand="import sys; m = sys.modules.get('mGearRiggingToolkit.mGearRiggingToolkit') or sys.modules.get('mGearRiggingToolkit') or sys.modules.get('__main__'); hasattr(m, '_on_workspace_closed') and m._on_workspace_closed()"
    )

    workspace_widget = _get_workspace_widget()
    layout = workspace_widget.layout() if workspace_widget.layout() else QtWidgets.QVBoxLayout(workspace_widget)
    custom_ui = mGearToolUI()
    layout.addWidget(custom_ui)

    cmds.workspaceControl(WORKSPACE_NAME, e=True, visible=True)
    _schedule_geometry_restore(saved_geom, custom_ui)

    return custom_ui

# --------------------------------------------------------------------------
# Run the tool
# --------------------------------------------------------------------------
if __name__ == "__main__":
    show_mGear_tool(force_rebuild=True)
