using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

// Compiled during setup by installer_core.py using the .NET Framework that ships with Windows.
// Chrome launches this EXE directly. It pipes unmodified binary frames to
// the Python host; no JSON passes through a shell and nothing is printed to stdout.
public static class NativeLauncher {
    // Job Object with KILL_ON_JOB_CLOSE, so a hard-killed python (browser crash,
    // launcher timeout) cannot orphan its yt-dlp/ffmpeg children. Best effort:
    // every failure here only logs to stderr and the launcher runs as before.
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateJobObject(IntPtr securityAttributes, string name);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetInformationJobObject(IntPtr job, int infoClass, IntPtr info, uint infoLength);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);

    static IntPtr PutInJob(Process process) {
        IntPtr job = IntPtr.Zero;
        try {
            job = CreateJobObject(IntPtr.Zero, null);
            if (job == IntPtr.Zero) return IntPtr.Zero;
            byte[] limits = new byte[144];      // JOBOBJECT_EXTENDED_LIMIT_INFORMATION (x64 size)
            Array.Copy(BitConverter.GetBytes(0x00002000u), 0, limits, 16, 4);   // LimitFlags: KILL_ON_JOB_CLOSE
            GCHandle pinned = GCHandle.Alloc(limits, GCHandleType.Pinned);
            bool configured;
            try {
                configured = SetInformationJobObject(job, 9, pinned.AddrOfPinnedObject(), (uint)limits.Length);
            } finally { pinned.Free(); }
            if (configured && AssignProcessToJobObject(job, process.Handle)) return job;
            Console.Error.WriteLine("Brave Music Native Launcher: could not place the helper in a job object (continuing without it)");
            CloseHandle(job);
            return IntPtr.Zero;
        } catch (Exception ex) {
            Console.Error.WriteLine("Brave Music Native Launcher: job object unavailable (" + ex.Message + "; continuing without it)");
            if (job != IntPtr.Zero) CloseHandle(job);
            return IntPtr.Zero;
        }
    }

    public static int Main(string[] args) {
        Process python = null;
        IntPtr job = IntPtr.Zero;
        try {
            string root = Path.GetDirectoryName(System.Reflection.Assembly.GetExecutingAssembly().Location);
            string config = Path.Combine(root, "host-paths.txt");
            if (!File.Exists(config)) throw new Exception("host-paths.txt missing; reinstall native host");
            string[] lines = File.ReadAllLines(config, Encoding.UTF8);
            if (lines.Length < 2) throw new Exception("host-paths.txt requires python.exe and native_host.py");
            if (!File.Exists(lines[0]) || !File.Exists(lines[1])) throw new Exception("Python or native host script not found");
            var start = new ProcessStartInfo {
                FileName = lines[0],
                Arguments = "\"" + lines[1].Replace("\"", "") + "\"",
                WorkingDirectory = Path.GetDirectoryName(lines[1]),
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true
            };
            string tools = Path.GetFullPath(Path.Combine(root, "..", "tools"));
            string oldPath = start.EnvironmentVariables["PATH"] ?? "";
            start.EnvironmentVariables["PATH"] = tools + ";" + oldPath;
            // Scrub PYTHON* inheritance (Phase 3): the browser's environment must not be
            // able to shadow modules inside the embedded python (PYTHONPATH/PYTHONHOME/...).
            foreach (string key in start.EnvironmentVariables.Keys.Cast<string>().ToList()) {
                if (key.StartsWith("PYTHON", StringComparison.OrdinalIgnoreCase))
                    start.EnvironmentVariables.Remove(key);
            }
            start.EnvironmentVariables["PYTHONUTF8"] = "1";
            python = Process.Start(start);
            job = PutInJob(python);     // closing it at exit takes any surviving children with it
            Process child = python;
            Stream browserIn = Console.OpenStandardInput();
            Stream browserOut = Console.OpenStandardOutput();
            // Forward each chunk and FLUSH it. Stream.CopyTo leaves small writes in the pipe's 4 KB buffer
            // until the stream closes, and the browser keeps its end open, so the helper would never
            // receive the first request.
            var send = new Thread(() => {
                try {
                    byte[] buffer = new byte[65536];
                    Stream toChild = child.StandardInput.BaseStream;
                    int count;
                    while ((count = browserIn.Read(buffer, 0, buffer.Length)) > 0) {
                        toChild.Write(buffer, 0, count);
                        toChild.Flush();
                    }
                }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
                finally { try { child.StandardInput.Close(); } catch { } }
            });
            send.IsBackground = true;
            send.Start();
            var errors = new Thread(() => {
                try { child.StandardError.BaseStream.CopyTo(Console.OpenStandardError()); }
                catch (IOException) { }
            });
            errors.IsBackground = true;
            errors.Start();
            try {
                byte[] reply = new byte[65536];
                Stream fromChild = child.StandardOutput.BaseStream;
                int got;
                while ((got = fromChild.Read(reply, 0, reply.Length)) > 0) {
                    browserOut.Write(reply, 0, got);
                    browserOut.Flush();
                }
            }
            finally {
                try { child.WaitForExit(1500); } catch { }
                if (!child.HasExited) { try { child.Kill(); child.WaitForExit(3000); } catch { } }
            }
            return child.ExitCode;
        }
        catch (Exception ex) {
            Console.Error.WriteLine("Brave Music Native Launcher: " + ex.Message);
            if (python != null && !python.HasExited) { try { python.Kill(); } catch { } }
            return 1;
        }
        finally {
            if (job != IntPtr.Zero) CloseHandle(job);
        }
    }
}
