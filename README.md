# 文件夹图标修改器

这是一个 Windows 文件夹图标设置工具，可以从 `.ico`、`.exe` 和 `.dll` 文件中选择图标，并将图标应用到指定文件夹。

## 使用方法

1. 双击 `FolderIconChanger.exe` 启动程序。
2. 在“文件夹”输入框右侧点击浏览按钮，选择要修改图标的文件夹。
3. 在图标列表中选择一个图标。
4. 点击“应用”，等待状态栏显示应用结果。
5. 打开目标文件夹查看新的文件夹图标。若资源管理器仍显示旧图标，请按 `F5` 刷新，或关闭后重新打开该文件夹。

## 添加图标

1. 点击“添加”。
2. 选择一个图标来源文件：`.ico`、`.exe` 或 `.dll`。
3. 在图标选择窗口中选择需要的图标，然后点击确认。
4. 添加的图标会出现在主界面的图标列表中。

添加图标时可以选择多个图标：

- 按住 `Ctrl` 单击，可逐个选择或取消选择。
- 点击“全选”，可选择全部图标。
- 再次按住 `Ctrl` 单击某个图标，可取消该图标的选择。

## 管理图标列表

- 选择一个或多个图标后，点击“删除”即可移除选中项。
- 选中图标后按键盘上的 `Delete`，也可以删除选中项。
- 点击“清空”可以删除整个图标列表。
- 图标列表会自动保存，重新启动程序后会自动恢复。

## 注意事项

- 程序仅适用于 Windows 10 和 Windows 11。
- 添加到列表中的图标来自原始 `.ico`、`.exe` 或 `.dll` 文件。请不要移动、重命名或删除这些来源文件，否则程序下次启动时可能无法恢复对应图标。
- 设置图标后不要删除目标文件夹中的 `desktop.ini` 文件，否则自定义图标可能失效。
- 普通文件夹通常不需要管理员权限。如果目标文件夹没有写入权限，请选择有权限修改的文件夹，或使用管理员账户运行程序。
- 某些 Windows 文件夹受到系统保护，可能无法修改图标。

## 图标列表保存位置

程序会将图标列表保存到当前用户的本地配置文件中：

```text
%LOCALAPPDATA%\FolderIconChanger\settings.ini
```

通常对应以下位置：

```text
C:\Users\你的用户名\AppData\Local\FolderIconChanger\settings.ini
```

如果需要重置已保存的图标列表：

1. 退出程序。
2. 在文件资源管理器地址栏输入 `%LOCALAPPDATA%\FolderIconChanger`。
3. 删除其中的 `settings.ini`。
4. 重新启动程序。

## 常见问题

### 应用后图标没有立即变化

Windows 可能仍在使用旧的图标缓存，请依次尝试：

1. 在目标文件夹窗口按 `F5` 刷新。
2. 关闭目标文件夹窗口后重新打开。
3. 重启 Windows 资源管理器。
4. 重新点击“应用”后等待几秒。

### 提示参数错误或应用失败

请确认：

- 选择的是实际存在的文件夹。
- 当前账户对该文件夹具有写入权限。
- 图标来源文件仍然存在。
- 目标文件夹没有被其他程序锁定。

如果问题仍然存在，请先关闭文件夹窗口，再重新启动程序尝试。

### 程序无法启动

请确认使用的是 `dist` 文件夹中的 `FolderIconChanger.exe`，并检查 Windows Defender 或安全软件是否拦截了程序。

普通用户只需要运行 EXE 文件，不需要额外安装 Python、PyQt5 或其他运行库。
## Python 开发与打包

本节面向需要修改源码或重新构建程序的开发者。项目使用 Python 和 PyQt5，依赖及打包工具版本已记录在 `requirements.txt` 中。建议在 Windows 下使用项目专用的 Conda 环境，避免污染系统 Python。

### 准备开发环境

在 Anaconda Prompt 或已经初始化 Conda 的 PowerShell 中执行：

```powershell
conda activate env_python
Set-Location "项目目录路径"
python -m pip install -r requirements.txt
```

如果不使用 `conda activate`，也可以直接调用指定环境中的 Python：

```powershell
$python = "C:\Users\Wang\App\miniconda3\envs\env_python\python.exe"
& $python -m pip install -r requirements.txt
```

安装完成后，可以直接运行源码进行开发调试：

```powershell
python folder_icon_changer.py
```

### 使用 PyInstaller 打包

请确保当前工作目录是项目根目录，并且以下文件位于同一目录：

- `folder_icon_changer.py`：程序入口源码。
- `FolderIconChanger.spec`：PyInstaller 打包配置。
- `icon.png`：程序运行时使用的窗口图标，作为数据文件打包进程序。
- `icon-converted.ico`：Windows EXE 文件本身使用的图标。

执行以下命令打包：

```powershell
python -m PyInstaller --clean --noconfirm FolderIconChanger.spec
```

也可以使用指定 Conda 环境的 Python 执行：

```powershell
$python = "C:\Users\Wang\App\miniconda3\envs\env_python\python.exe"
& $python -m PyInstaller --clean --noconfirm FolderIconChanger.spec
```

打包成功后，单文件程序通常位于：

```text
dist\FolderIconChanger.exe
```

`--clean` 会清理 PyInstaller 的缓存，`--noconfirm` 会自动覆盖已有构建结果。项目根目录下的 `build` 和 `dist` 是构建产物，已在 `.gitignore` 中排除。发布时只需分发 `dist\FolderIconChanger.exe`，不需要安装 Python 或 PyQt5。

如果修改了 `icon.png` 或 `icon-converted.ico`，请重新执行上述命令，新的图标才会写入 EXE。
