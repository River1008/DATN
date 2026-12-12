using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;

internal static class IrisInstaller
{
    internal const string Version = "@@VERSION@@";
    private const string PayloadHash = "@@PAYLOAD_HASH@@";

    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            if (args.Length == 2 && args[0] == "--extract")
            {
                string folder = Path.GetFullPath(args[1]);
                if (Directory.Exists(folder) && Directory.GetFileSystemEntries(folder).Length != 0)
                    throw new IOException("Extract destination must be empty.");
                Extract(folder);
                return 0;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (InstallerForm form = new InstallerForm()) Application.Run(form);
            return 0;
        }
        catch (Exception ex)
        {
            if (args.Length == 0) MessageBox.Show(ex.Message, "Lỗi bộ cài IRIS", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    internal static void Extract(string destination)
    {
        string root = Path.GetFullPath(destination).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        Directory.CreateDirectory(root);
        using (Stream resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("Iris.Payload.zip"))
        {
            if (resource == null) throw new IOException("Thiếu gói chương trình trong bộ cài.");
            using (SHA256 sha = SHA256.Create())
            {
                string actual = BitConverter.ToString(sha.ComputeHash(resource)).Replace("-", "");
                if (!String.Equals(actual, PayloadHash, StringComparison.OrdinalIgnoreCase))
                    throw new IOException("Bộ cài bị chép thiếu hoặc hỏng. Hãy chép lại file EXE.");
            }
            resource.Position = 0;
            using (ZipArchive archive = new ZipArchive(resource, ZipArchiveMode.Read))
            {
                foreach (ZipArchiveEntry entry in archive.Entries)
                {
                    string file = Path.GetFullPath(Path.Combine(root, entry.FullName.Replace('/', Path.DirectorySeparatorChar)));
                    if (!file.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new IOException("Đường dẫn trong gói cài không hợp lệ.");
                    if (entry.FullName.EndsWith("/")) { Directory.CreateDirectory(file); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    using (Stream input = entry.Open())
                    using (FileStream output = new FileStream(file, FileMode.CreateNew, FileAccess.Write)) input.CopyTo(output);
                }
            }
        }
    }
}

internal sealed class InstallerForm : Form
{
    private readonly TextBox folder = new TextBox();
    private readonly TextBox log = new TextBox();
    private readonly Button browse = new Button();
    private readonly Button install = new Button();
    private readonly Button close = new Button();
    private readonly CheckBox openBrowser = new CheckBox();
    private readonly Label status = new Label();
    private bool working;

    internal InstallerForm()
    {
        Text = "IRIS — Cài đặt & Cập nhật " + IrisInstaller.Version;
        Font = new Font("Segoe UI", 10F);
        ClientSize = new Size(790, 570);
        MinimumSize = MaximumSize = Size;
        StartPosition = FormStartPosition.CenterScreen;
        MaximizeBox = false;
        BackColor = Color.White;
        AddLabel("Cài đặt / cập nhật hệ thống mống mắt", 22, 18, 745, 34, true);
        AddLabel("Phiên bản " + IrisInstaller.Version + " · Windows 10/11 64-bit", 24, 56, 740, 24, false);
        AddLabel("Chọn thư mục GỐC đang chứa web_admin và ai_service, hoặc một thư mục mới.", 24, 94, 740, 24, false);
        folder.SetBounds(24, 124, 620, 29);
        folder.Text = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "IrisLabSecurity");
        Controls.Add(folder);
        browse.Text = "Chọn thư mục…";
        browse.SetBounds(654, 121, 112, 34);
        browse.Click += delegate
        {
            using (FolderBrowserDialog dialog = new FolderBrowserDialog())
            {
                dialog.Description = "Chọn thư mục gốc hệ thống IRIS (không chọn riêng web_admin)";
                dialog.ShowNewFolderButton = true;
                if (Directory.Exists(folder.Text)) dialog.SelectedPath = folder.Text;
                if (dialog.ShowDialog(this) == DialogResult.OK) folder.Text = dialog.SelectedPath;
            }
        };
        Controls.Add(browse);
        AddLabel("Giữ nguyên nhân viên, mẫu mống mắt, database và cấu hình máy đích.\nMã cũ được sao lưu trước khi cập nhật. Cần Internet nếu máy thiếu môi trường chạy.", 24, 168, 742, 50, false);
        log.SetBounds(24, 229, 742, 238);
        log.Multiline = true;
        log.ReadOnly = true;
        log.ScrollBars = ScrollBars.Vertical;
        log.BackColor = Color.FromArgb(246, 248, 250);
        log.Font = new Font("Consolas", 9F);
        Controls.Add(log);
        status.SetBounds(24, 476, 742, 24);
        status.Text = "Sẵn sàng. Bấm Cài đặt / Cập nhật để bắt đầu.";
        Controls.Add(status);
        openBrowser.SetBounds(24, 519, 350, 28);
        openBrowser.Text = "Mở trang đăng nhập khi hoàn tất";
        openBrowser.Checked = true;
        Controls.Add(openBrowser);
        install.Text = "Cài đặt / Cập nhật";
        install.SetBounds(452, 515, 191, 35);
        install.Click += Install;
        Controls.Add(install);
        close.Text = "Đóng";
        close.SetBounds(654, 515, 112, 35);
        close.Click += delegate { Close(); };
        Controls.Add(close);
        FormClosing += delegate(object sender, FormClosingEventArgs e)
        {
            if (working) { e.Cancel = true; status.Text = "Đang cài đặt. Vui lòng chờ để bảo đảm sao lưu và cập nhật hoàn tất."; }
        };
    }

    private void AddLabel(string text, int x, int y, int w, int h, bool title)
    {
        Label label = new Label();
        label.Text = text; label.SetBounds(x, y, w, h);
        if (title) label.Font = new Font("Segoe UI", 16F, FontStyle.Bold);
        Controls.Add(label);
    }

    private void Log(string text)
    {
        if (text == null || IsDisposed) return;
        if (InvokeRequired) { BeginInvoke(new Action<string>(Log), text); return; }
        log.AppendText(text + Environment.NewLine);
    }

    private static string Quote(string value) { return "\"" + value.TrimEnd('\\') + "\""; }

    private void Install(object sender, EventArgs args)
    {
        string target;
        try
        {
            target = Path.GetFullPath(folder.Text.Trim());
            if (target.TrimEnd('\\') == Path.GetPathRoot(target).TrimEnd('\\')) throw new IOException("Hãy chọn một thư mục, không chọn cả ổ đĩa.");
        }
        catch (Exception ex) { MessageBox.Show(this, ex.Message, "Thư mục chưa hợp lệ"); return; }
        working = true;
        install.Enabled = browse.Enabled = folder.Enabled = close.Enabled = openBrowser.Enabled = false;
        status.Text = "Đang kiểm tra, sao lưu và cập nhật…";
        string staging = Path.Combine(Path.GetTempPath(), "IrisInstaller-" + Guid.NewGuid().ToString("N"));
        BackgroundWorker worker = new BackgroundWorker();
        worker.DoWork += delegate(object s, DoWorkEventArgs e)
        {
            try
            {
                Log("[IRIS] Kiểm tra SHA256 và giải nén gói cài " + IrisInstaller.Version);
                IrisInstaller.Extract(staging);
                ProcessStartInfo info = new ProcessStartInfo();
                info.FileName = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
                info.Arguments = "-NoProfile -ExecutionPolicy Bypass -File " + Quote(Path.Combine(staging, @"deployment\Apply-Update.ps1")) +
                    " -SourceDirectory " + Quote(staging) + " -Destination " + Quote(target);
                info.UseShellExecute = false;
                info.CreateNoWindow = true;
                info.RedirectStandardOutput = info.RedirectStandardError = true;
                info.StandardOutputEncoding = info.StandardErrorEncoding = Encoding.UTF8;
                info.EnvironmentVariables["PYTHONUTF8"] = "1";
                info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                using (Process process = new Process())
                {
                    process.StartInfo = info;
                    process.OutputDataReceived += delegate(object p, DataReceivedEventArgs line) { Log(line.Data); };
                    process.ErrorDataReceived += delegate(object p, DataReceivedEventArgs line) { Log(line.Data); };
                    process.Start(); process.BeginOutputReadLine(); process.BeginErrorReadLine(); process.WaitForExit();
                    e.Result = process.ExitCode;
                }
            }
            finally
            {
                // Only this uniquely-created staging directory is ever removed.
                string tempRoot = Path.GetFullPath(Path.GetTempPath()).TrimEnd('\\') + "\\";
                if (Path.GetFullPath(staging).StartsWith(tempRoot, StringComparison.OrdinalIgnoreCase) &&
                    Path.GetFileName(staging).StartsWith("IrisInstaller-", StringComparison.Ordinal) && Directory.Exists(staging))
                    { try { Directory.Delete(staging, true); } catch { } }
            }
        };
        worker.RunWorkerCompleted += delegate(object s, RunWorkerCompletedEventArgs e)
        {
            working = false;
            install.Enabled = browse.Enabled = folder.Enabled = close.Enabled = openBrowser.Enabled = true;
            int code = e.Error == null ? (int)e.Result : 1;
            string message;
            if (code == 0)
            {
                message = "Cài đặt / cập nhật thành công. Hệ thống đã qua kiểm tra khởi động.";
                status.ForeColor = Color.DarkGreen;
                if (openBrowser.Checked) Process.Start(new ProcessStartInfo("http://127.0.0.1:3000/web_admin/login.php") { UseShellExecute = true });
            }
            else if (code == 2)
            {
                message = "Đã cập nhật mã, nhưng chưa khởi động được. Xem lỗi phía trên và .runtime\\logs\\setup.log.";
                status.ForeColor = Color.DarkOrange;
            }
            else
            {
                message = "Cài đặt chưa hoàn tất. Xem lỗi phía trên trước khi thử lại.";
                status.ForeColor = Color.DarkRed;
            }
            if (e.Error != null) Log(e.Error.Message);
            status.Text = message;
            Log(message);
            MessageBox.Show(this, message, "IRIS " + IrisInstaller.Version, MessageBoxButtons.OK, code == 0 ? MessageBoxIcon.Information : MessageBoxIcon.Warning);
            worker.Dispose();
        };
        worker.RunWorkerAsync();
    }
}
