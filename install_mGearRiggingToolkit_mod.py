"""
Drag and drop this file into Maya viewport to install/uninstall mGear Rigging Toolkit
Uses Maya module (.mod) system - does NOT modify userSetup.py
"""
import maya.cmds as cmds
import maya.mel as mel
import os
import shutil

# Try to import Qt - Maya 2025+ uses PySide6, older versions use PySide2
try:
    from PySide6 import QtWidgets, QtGui, QtCore
    print("Using PySide6")
except ImportError:
    try:
        from PySide2 import QtWidgets, QtGui, QtCore
        print("Using PySide2")
    except ImportError:
        cmds.error("Could not import PySide2 or PySide6. Please make sure you're running this in Maya.")

TOOL_NAME = "mGearRiggingToolkit"
TOOL_VERSION = "1.0"


def onMayaDroppedPythonFile(*args, **kwargs):
    """This function is called when you drag-drop a .py file into Maya"""

    # Get the original installer path
    original_installer_path = None
    if args and len(args) > 0:
        original_installer_path = args[0]
        print(f"Original installer path from args: {original_installer_path}")

    if not original_installer_path:
        original_installer_path = __file__

    original_installer_dir = os.path.dirname(original_installer_path)
    print(f"Original installer directory: {original_installer_dir}")

    # Get Maya modules directory
    maya_app_dir = cmds.internalVar(userAppDir=True)
    maya_modules_dir = os.path.join(maya_app_dir, 'modules')

    # Tool paths
    tool_module_path = os.path.join(maya_modules_dir, TOOL_NAME)
    mod_file_path = os.path.join(maya_modules_dir, f"{TOOL_NAME}.mod")

    # Check if already installed
    tool_installed = os.path.exists(tool_module_path) or os.path.exists(mod_file_path)

    # Detect Maya version
    maya_version = cmds.about(version=True)

    # Show install/uninstall dialog
    splash_path = os.path.join(original_installer_dir, "mGearRiggingToolkit_splash.png")

    if tool_installed:
        dialog = InstalledDialog(maya_version, splash_path)
        result = dialog.exec_()

        if result == QtWidgets.QDialog.Rejected:
            return
        elif dialog.action == "uninstall":
            uninstall_tool(maya_modules_dir, tool_module_path, mod_file_path, maya_version, splash_path)
            return

    install_tool(maya_modules_dir, tool_module_path, mod_file_path, maya_version, original_installer_dir)


class InstalledDialog(QtWidgets.QDialog):
    """Custom dialog for already installed scenario"""
    def __init__(self, maya_version, splash_path, parent=None):
        super(InstalledDialog, self).__init__(parent)
        self.action = "reinstall"
        self.setWindowTitle("mGear Rigging Toolkit")
        self.setMinimumWidth(600)

        layout = QtWidgets.QVBoxLayout(self)

        if os.path.exists(splash_path):
            splash_label = QtWidgets.QLabel()
            pixmap = QtGui.QPixmap(splash_path)
            try:
                splash_label.setPixmap(pixmap.scaled(600, 368, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation))
                splash_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            except AttributeError:
                splash_label.setPixmap(pixmap.scaled(600, 368, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
                splash_label.setAlignment(QtCore.Qt.AlignCenter)
            layout.addWidget(splash_label)

        title = QtWidgets.QLabel("<b style='font-size:16px; color:#69a47f;'>mGear Rigging Toolkit</b>")
        try:
            title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        except AttributeError:
            title.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(title)

        message = QtWidgets.QLabel(f"Already installed in Maya {maya_version}.<br><br>What would you like to do?")
        try:
            message.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        except AttributeError:
            message.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(message)

        button_layout = QtWidgets.QHBoxLayout()

        reinstall_btn = QtWidgets.QPushButton("Reinstall")
        reinstall_btn.setStyleSheet("background-color: #69a47f; color: #000; font-weight: bold; padding: 8px;")
        reinstall_btn.clicked.connect(self.reinstall)

        uninstall_btn = QtWidgets.QPushButton("Uninstall")
        uninstall_btn.setStyleSheet("background-color: #d15e00; color: #fff; font-weight: bold; padding: 8px;")
        uninstall_btn.clicked.connect(self.uninstall)

        cancel_btn = QtWidgets.QPushButton("Cancel")
        cancel_btn.setStyleSheet("padding: 8px;")
        cancel_btn.clicked.connect(self.reject)

        button_layout.addWidget(reinstall_btn)
        button_layout.addWidget(uninstall_btn)
        button_layout.addWidget(cancel_btn)

        layout.addLayout(button_layout)

    def reinstall(self):
        self.action = "reinstall"
        self.accept()

    def uninstall(self):
        self.action = "uninstall"
        self.accept()


class CompletionDialog(QtWidgets.QDialog):
    """Custom dialog for installation/uninstall completion"""
    def __init__(self, title, message_lines, splash_path, parent=None):
        super(CompletionDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(600)

        layout = QtWidgets.QVBoxLayout(self)

        if os.path.exists(splash_path):
            splash_label = QtWidgets.QLabel()
            pixmap = QtGui.QPixmap(splash_path)
            try:
                splash_label.setPixmap(pixmap.scaled(600, 368, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation))
                splash_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            except AttributeError:
                splash_label.setPixmap(pixmap.scaled(600, 368, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
                splash_label.setAlignment(QtCore.Qt.AlignCenter)
            layout.addWidget(splash_label)

        title_label = QtWidgets.QLabel("<b style='font-size:16px; color:#69a47f;'>mGear Rigging Toolkit</b>")
        try:
            title_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        except AttributeError:
            title_label.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(title_label)

        for line in message_lines:
            label = QtWidgets.QLabel(line)
            try:
                label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            except AttributeError:
                label.setAlignment(QtCore.Qt.AlignCenter)
            layout.addWidget(label)

        ok_btn = QtWidgets.QPushButton("OK")
        ok_btn.setStyleSheet("background-color: #69a47f; color: #000; font-weight: bold; padding: 10px; min-width: 100px;")
        ok_btn.clicked.connect(self.accept)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(ok_btn)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)


def install_tool(maya_modules_dir, tool_module_path, mod_file_path, maya_version, original_installer_dir):
    """Install the mGear Rigging Toolkit using Maya module system"""

    tool_script_name = "mGearRiggingToolkit.py"
    tool_script_source = os.path.join(original_installer_dir, tool_script_name)
    icon_name = "mGearRiggingToolkit_icon.png"
    icon_source = os.path.join(original_installer_dir, icon_name)
    splash_name = "mGearRiggingToolkit_splash.png"
    splash_source = os.path.join(original_installer_dir, splash_name)
    help_name = "HELP.html"
    help_source = os.path.join(original_installer_dir, help_name)

    print("="*60)
    print("INSTALLING MGEAR RIGGING TOOLKIT (Module System)")
    print("="*60)

    # Create modules directory if it doesn't exist
    if not os.path.exists(maya_modules_dir):
        os.makedirs(maya_modules_dir)
        print(f"Created modules directory: {maya_modules_dir}")

    # Create tool module folder structure
    scripts_dir = os.path.join(tool_module_path, "scripts")
    tool_package_dir = os.path.join(scripts_dir, TOOL_NAME)
    icons_dir = os.path.join(tool_module_path, "icons")

    for folder in [tool_module_path, scripts_dir, tool_package_dir, icons_dir]:
        if not os.path.exists(folder):
            os.makedirs(folder)
            print(f"Created folder: {folder}")

    # Copy tool script to package
    if os.path.exists(tool_script_source):
        dest = os.path.join(tool_package_dir, tool_script_name)
        shutil.copy2(tool_script_source, dest)
        print(f"Copied: {tool_script_name}")
    else:
        cmds.warning(f"Could not find {tool_script_name}")
        return

    # Copy icon
    if os.path.exists(icon_source):
        shutil.copy2(icon_source, os.path.join(icons_dir, icon_name))
        shutil.copy2(icon_source, os.path.join(tool_package_dir, icon_name))
        print(f"Copied: {icon_name}")

    # Copy splash
    if os.path.exists(splash_source):
        shutil.copy2(splash_source, os.path.join(tool_package_dir, splash_name))
        print(f"Copied: {splash_name}")

    # Copy help doc
    if os.path.exists(help_source):
        shutil.copy2(help_source, os.path.join(tool_package_dir, help_name))
        print(f"Copied: {help_name}")

    # Create __init__.py for the package
    init_content = '''# mGear Rigging Toolkit Package
from .mGearRiggingToolkit import show_mGear_tool
'''
    with open(os.path.join(tool_package_dir, "__init__.py"), 'w') as f:
        f.write(init_content)
    print("Created: __init__.py")

    # Create plug-in for auto-loading menu (plug-ins ARE auto-loaded, userSetup.py from modules is NOT)
    plugin_dir = os.path.join(tool_module_path, "plug-ins")
    if not os.path.exists(plugin_dir):
        os.makedirs(plugin_dir)
        print(f"Created folder: {plugin_dir}")

    plugin_content = '''# mGear Rigging Toolkit - Auto Menu Plugin
import maya.cmds as cmds
import maya.api.OpenMaya as om

# Plugin info
PLUGIN_NAME = "mGearRiggingToolkit_menu"
PLUGIN_VERSION = "1.0"
PLUGIN_AUTHOR = "Milio Serrano"
PLUGIN_VENDOR = "Milio Serrano"

def maya_useNewAPI():
    pass

def find_mgear_submenu(label):
    """Find mGear submenu by label name."""
    try:
        import mgear
        if mgear.menu_id is None:
            return None
        items = cmds.menu(mgear.menu_id, query=True, itemArray=True) or []
        for item in items:
            if cmds.menuItem(item, query=True, label=True) == label:
                return item
    except:
        pass
    return None

def create_mgear_rigging_menu():
    """Add mGear Rigging Toolkit to Shifter menu"""
    try:
        import mgear

        if mgear.menu_id is None:
            return False

        # Find Shifter submenu
        shifter_menu = find_mgear_submenu("Shifter")
        if not shifter_menu:
            return False

        # Check if already installed
        if cmds.menuItem('mGearRiggingToolkitMenuItem', exists=True):
            return True

        # Get items inside Shifter submenu
        cmds.setParent(shifter_menu, menu=True)
        shifter_items = cmds.menu(shifter_menu, query=True, itemArray=True) or []

        if not shifter_items:
            return False

        first_item = shifter_items[0]

        # Insert after first item (as second entry)
        cmds.menuItem(
            'mGearRiggingToolkitMenuItem',
            label='Rigging Toolkit',
            parent=shifter_menu,
            insertAfter=first_item,
            image='mgear_tool.svg',
            command='import mGearRiggingToolkit; mGearRiggingToolkit.show_mGear_tool()'
        )
        return True

    except ImportError:
        return False

_retry_count = 0

def deferred_menu_install():
    """Try to install menu, retry if mGear not ready yet."""
    global _retry_count
    if not create_mgear_rigging_menu():
        _retry_count += 1
        if _retry_count < 10:
            # mGear not ready, try again with another deferred call
            cmds.evalDeferred(deferred_menu_install, lowestPriority=True)

def initializePlugin(plugin):
    """Called when plugin loads."""
    pluginFn = om.MFnPlugin(plugin, PLUGIN_VENDOR, PLUGIN_VERSION)
    global _retry_count
    _retry_count = 0
    cmds.evalDeferred(deferred_menu_install, lowestPriority=True)

def uninitializePlugin(plugin):
    """Called when plugin unloads."""
    if cmds.menuItem('mGearRiggingToolkitMenuItem', exists=True):
        cmds.deleteUI('mGearRiggingToolkitMenuItem')
'''
    plugin_path = os.path.join(plugin_dir, "mGearRiggingToolkit_menu.py")
    with open(plugin_path, 'w') as f:
        f.write(plugin_content)
    print("Created: mGearRiggingToolkit_menu.py (plug-in)")

    # Create .mod file
    # Use forward slashes for cross-platform compatibility
    module_path_for_mod = tool_module_path.replace('\\', '/')
    visibility_tool_dir = os.path.abspath(
        os.path.join(original_installer_dir, os.pardir, os.pardir, "VisibilityTool")
    )
    mod_content = f'''+ {TOOL_NAME} {TOOL_VERSION} {module_path_for_mod}
icons: icons
plug-ins: plug-ins
'''
    if os.path.isfile(os.path.join(visibility_tool_dir, "mgear_visibility_tool.py")):
        mod_content += "PYTHONPATH +:= {}\n".format(visibility_tool_dir.replace('\\', '/'))
    with open(mod_file_path, 'w') as f:
        f.write(mod_content)
    print(f"Created: {TOOL_NAME}.mod")

    # Load plugin from full path for current session (module not loaded yet)
    plugin_name = "mGearRiggingToolkit_menu"
    plugin_full_path = os.path.join(plugin_dir, "mGearRiggingToolkit_menu.py")
    cmds.loadPlugin(plugin_full_path, quiet=True)
    cmds.pluginInfo(plugin_full_path, edit=True, autoload=True)
    print(f"Loaded and enabled auto-load for plugin: {plugin_name}")

    # Add tool package to sys.path for current session
    import sys
    if tool_package_dir not in sys.path:
        sys.path.insert(0, tool_package_dir)
    if os.path.isfile(os.path.join(visibility_tool_dir, "mgear_visibility_tool.py")):
        if visibility_tool_dir not in sys.path:
            sys.path.insert(0, visibility_tool_dir)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    # Create menu for current session (inside Shifter menu)
    def install_menu_now():
        try:
            import mgear
            if mgear.menu_id is None:
                cmds.warning("mGear menu not found")
                return

            # Find Shifter submenu by label
            shifter_menu = None
            items = cmds.menu(mgear.menu_id, query=True, itemArray=True) or []
            for item in items:
                if cmds.menuItem(item, query=True, label=True) == "Shifter":
                    shifter_menu = item
                    break

            if not shifter_menu:
                cmds.warning("Shifter menu not found")
                return

            # Check if already installed
            if cmds.menuItem('mGearRiggingToolkitMenuItem', exists=True):
                cmds.deleteUI('mGearRiggingToolkitMenuItem')

            # Get items inside Shifter submenu
            cmds.setParent(shifter_menu, menu=True)
            shifter_items = cmds.menu(shifter_menu, query=True, itemArray=True) or []

            if not shifter_items:
                cmds.warning("Shifter menu is empty")
                return

            first_item = shifter_items[0]

            # Insert after first item (as second entry)
            cmds.menuItem(
                'mGearRiggingToolkitMenuItem',
                label='Rigging Toolkit',
                parent=shifter_menu,
                insertAfter=first_item,
                image='mgear_tool.svg',
                command='import mGearRiggingToolkit; mGearRiggingToolkit.show_mGear_tool()'
            )
            print("Created menu in Shifter submenu")

        except ImportError:
            cmds.warning("mGear not found - menu not created")

    install_menu_now()

    # Update existing shelf button if found, otherwise create a new one
    shelf_top = mel.eval('$tmp = $gShelfTopLevel')
    current_shelf = mel.eval('tabLayout -q -selectTab $gShelfTopLevel;')
    icon_path = os.path.join(icons_dir, icon_name).replace('\\', '/')
    shelf_label = "mGear Rigging Toolkit"
    shelf_command = "import mGearRiggingToolkit; mGearRiggingToolkit.show_mGear_tool()"

    existing_button = None
    all_shelves = cmds.tabLayout(shelf_top, q=True, childArray=True) or []
    for shelf in all_shelves:
        if not cmds.shelfLayout(shelf, exists=True):
            continue
        for child in cmds.shelfLayout(shelf, q=True, childArray=True) or []:
            if cmds.shelfButton(child, exists=True):
                btn_label = cmds.shelfButton(child, q=True, label=True)
                btn_annot = cmds.shelfButton(child, q=True, annotation=True)
                if btn_label == shelf_label or btn_annot == shelf_label:
                    existing_button = child
                    break
        if existing_button:
            break

    if existing_button:
        cmds.shelfButton(
            existing_button,
            edit=True,
            image=icon_path,
            label=shelf_label,
            command=shelf_command,
            sourceType="python",
            annotation=shelf_label,
        )
        shelf_status_text = "Shelf button updated"
        print("Updated existing shelf button")
    else:
        cmds.shelfButton(
            parent=current_shelf,
            image=icon_path,
            label=shelf_label,
            command=shelf_command,
            sourceType="python",
            annotation=shelf_label,
        )
        shelf_status_text = "Shelf button added"
        print("Created shelf button")

    print("="*60)
    print("INSTALLATION COMPLETE")
    print("="*60)

    # Show completion dialog
    splash_dest = os.path.join(tool_package_dir, splash_name)
    final_splash = splash_dest if os.path.exists(splash_dest) else splash_source

    message_lines = [
        f"<br>Successfully installed to Maya {maya_version}!<br>",
        f"<span style='color:#888; font-size:10px;'>Location: {tool_module_path}</span><br>",
        "<span style='color:#69a47f;'>✓</span> Created module folder structure",
        "<span style='color:#69a47f;'>✓</span> Created .mod file",
        "<span style='color:#69a47f;'>✓</span> Created auto-load plug-in",
        "<span style='color:#69a47f;'>✓</span> Tool files copied",
        f"<span style='color:#69a47f;'>✓</span> {shelf_status_text}",
        "<span style='color:#69a47f;'>✓</span> Menu added to Shifter<br>",
        "<i style='font-size:10px; color:#888;'>Does NOT modify your userSetup.py</i>"
    ]

    dialog = CompletionDialog("Installation Complete", message_lines, final_splash)
    dialog.exec_()


def uninstall_tool(maya_modules_dir, tool_module_path, mod_file_path, maya_version, splash_path):
    """Uninstall the mGear Rigging Toolkit"""

    print("="*60)
    print("UNINSTALLING MGEAR RIGGING TOOLKIT")
    print("="*60)

    # Unload and disable auto-load for the plugin
    plugin_name = "mGearRiggingToolkit_menu"
    plugin_file = "mGearRiggingToolkit_menu.py"
    plugin_full_path = os.path.join(tool_module_path, "plug-ins", plugin_file)

    # Try to unload by name first, then by full path
    try:
        # Check if loaded by name
        if cmds.pluginInfo(plugin_name, query=True, loaded=True):
            cmds.pluginInfo(plugin_name, edit=True, autoload=False)
            cmds.unloadPlugin(plugin_name)
            print(f"Unloaded plugin: {plugin_name}")
    except:
        pass

    try:
        # Check if loaded by full path
        if cmds.pluginInfo(plugin_full_path, query=True, loaded=True):
            cmds.pluginInfo(plugin_full_path, edit=True, autoload=False)
            cmds.unloadPlugin(plugin_full_path)
            print(f"Unloaded plugin: {plugin_full_path}")
    except:
        pass

    # Remove menu from current session
    if cmds.menuItem('mGearRiggingToolkitMenuItem', exists=True):
        cmds.deleteUI('mGearRiggingToolkitMenuItem')
        print("Removed menu item")

    # Delete .mod file
    if os.path.exists(mod_file_path):
        try:
            os.remove(mod_file_path)
            print(f"Deleted: {mod_file_path}")
        except Exception as e:
            print(f"Could not delete .mod file: {e}")

    # Delete module folder
    if os.path.exists(tool_module_path):
        try:
            shutil.rmtree(tool_module_path)
            print(f"Deleted folder: {tool_module_path}")
        except Exception as e:
            print(f"Could not delete folder: {e}")

    print("="*60)
    print("UNINSTALL COMPLETE")
    print("="*60)

    # Show completion dialog
    message_lines = [
        f"<br>Successfully uninstalled from Maya {maya_version}!<br>",
        "<span style='color:#69a47f;'>✓</span> Plugin unloaded",
        "<span style='color:#69a47f;'>✓</span> Module folder removed",
        "<span style='color:#69a47f;'>✓</span> .mod file removed",
        "<span style='color:#69a47f;'>✓</span> Menu removed<br>",
        "<i style='font-size:10px; color:#888;'>Note: Shelf buttons must be manually deleted.</i>"
    ]

    dialog = CompletionDialog("Uninstall Complete", message_lines, splash_path)
    dialog.exec_()
