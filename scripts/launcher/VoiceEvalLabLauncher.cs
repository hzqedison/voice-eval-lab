using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

namespace VoiceEvalLab
{
    internal static class Launcher
    {
        [STAThread]
        private static int Main(string[] args)
        {
#if WIZARD_ENTRY
            string appTitle = "Voice Test Wizard";
#else
            string appTitle = "Voice Eval Lab";
#endif
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string venvPythonw = Path.Combine(baseDir, ".venv", "Scripts", "pythonw.exe");
            string guiScript = Path.Combine(baseDir, "gui_app.py");
            string setupScript = Path.Combine(baseDir, "scripts", "setup.ps1");
            if (!File.Exists(setupScript))
            {
                setupScript = Path.Combine(baseDir, "setup.ps1");
            }

            if (!File.Exists(guiScript))
            {
                MessageBox.Show(
                    "未找到主程序 gui_app.py，请确认可执行文件位于项目根目录。",
                    appTitle,
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }

            if (!File.Exists(venvPythonw))
            {
                if (!File.Exists(setupScript))
                {
                    MessageBox.Show(
                        "未检测到运行环境 (.venv) 且缺少 setup.ps1，请重新拉取完整仓库。",
                        "Voice Eval Lab",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return 1;
                }

                DialogResult ans = MessageBox.Show(
                    "首次运行检测到尚未初始化运行环境 (.venv)。\n\n是否立即自动配置 Python 依赖与本地引擎？（仅首次需要，完成后将自动打开软件）",
                    appTitle + " · 首次初始化",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Information
                );
                if (ans != DialogResult.Yes)
                {
                    return 0;
                }

                try
                {
                    var setupPsi = new ProcessStartInfo
                    {
                        FileName = "powershell.exe",
                        Arguments = "-NoProfile -ExecutionPolicy Bypass -File \"" + setupScript + "\"",
                        WorkingDirectory = baseDir,
                        UseShellExecute = true
                    };
                    using (Process p = Process.Start(setupPsi))
                    {
                        if (p != null)
                        {
                            p.WaitForExit();
                        }
                    }
                }
                catch (Exception ex)
                {
                    MessageBox.Show(
                        "启动初始化脚本失败：\n" + ex.Message,
                        "Voice Eval Lab",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return 1;
                }

                if (!File.Exists(venvPythonw))
                {
                    MessageBox.Show(
                        "环境初始化未完成，请检查上方控制台报错后再次双击 VoiceEvalLab.exe。",
                        "Voice Eval Lab",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning
                    );
                    return 1;
                }
            }

            var argBuilder = new StringBuilder();
            argBuilder.Append('"').Append(guiScript).Append('"');
#if WIZARD_ENTRY
            argBuilder.Append(" --wizard");
#endif
            if (args != null)
            {
                foreach (string a in args)
                {
                    if (!string.IsNullOrWhiteSpace(a))
                    {
                        argBuilder.Append(" \"").Append(a.Replace("\"", "\\\"")).Append('"');
                    }
                }
            }

            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = venvPythonw,
                    Arguments = argBuilder.ToString(),
                    WorkingDirectory = baseDir,
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                Process.Start(psi);
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "启动桌面客户端失败：\n" + ex.Message,
                    "Voice Eval Lab",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }
        }
    }
}
