// v8shim — прозора обгортка над 1cv8.exe / ibcmd.exe.
//
// Навіщо: ця інформаційна база (D:\DB83\Socar) ідентифікує користувача ЛИШЕ через
// файл параметрів з'єднання (/@) у cp1251. Якщо в командному рядку є будь-який із
// /F, /N, /P — платформа віддає «Користувач ІБ не ідентифікований». Навички
// epf-*/erf-*/db-* завжди додають /F і /N, тому з базою не працюють.
//
// Як працює:
//   • виклик як 1cv8.exe + (база) + (облікові дані) → шим пише тимчасовий файл /@
//     у системному ANSI-кодуванні (cp1251), прибирає /F, /S, /N, /P з командного
//     рядка і запускає справжню платформу як `DESIGNER /@"<файл>" <решта>`;
//   • виклик як 1cv8.exe без облікових даних → повний passthrough (байт-у-байт),
//     крім випадку autoBase, коли підставляються autoUser/autoPassword;
//   • виклик як ibcmd.exe → прозора передача справжньому ibcmd (навички шукають
//     ibcmd поруч із 1cv8.exe, а сам ibcmd без своїх DLL не запускається).
//
// Стандартний вивід і помилки дочірнього процесу прокачуються байт-у-байт, щоб
// навички бачили те саме, що бачили б при прямому запуску.
//
// Конфіг: v8shim.json поряд із цим exe.
//   real1cv8      — повний шлях до справжнього 1cv8.exe (обов'язково)
//   codepage      — кодова сторінка файлу /@ (за замовчуванням системна ANSI)
//   autoBase      — шлях файлової бази, для якої підставляти autoUser/autoPassword,
//                   якщо навичка не передала -UserName
//   autoUser / autoPassword — облікові дані для autoBase
//
// Збірка:
//   csc.exe /nologo /optimize /target:exe /out:1cv8.exe src\v8shim.cs
//   copy 1cv8.exe ibcmd.exe

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

internal static class V8Shim
{
    private const char RawMarker = '\u0001';

    private static int Main(string[] argv)
    {
        try
        {
            return Run();
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("v8shim: " + ex.GetType().Name + ": " + ex.Message);
            return 1;
        }
    }

    private static int Run()
    {
        // Платформа вибирає кодування виводу за кодовою сторінкою консолі: із UTF-8
        // консоллю вона пише UTF-8, без консолі — OEM cp866, і кирилиця в перехопленому
        // виводі псується. Виставляємо UTF-8, як це робить сам інструментарій.
        try { Console.OutputEncoding = new UTF8Encoding(false); } catch { }

        string shimDir = Path.GetDirectoryName(typeof(V8Shim).Assembly.Location);
        string cfgPath = Path.Combine(shimDir, "v8shim.json");

        string real = null, autoUser = null, autoPwd = null, autoBase = null;
        int codepage = 0;

        if (File.Exists(cfgPath))
        {
            string json = File.ReadAllText(cfgPath, Encoding.UTF8);
            real = JsonValue(json, "real1cv8");
            autoUser = JsonValue(json, "autoUser");
            autoPwd = JsonValue(json, "autoPassword");
            autoBase = JsonValue(json, "autoBase");
            string cps = JsonValue(json, "codepage");
            if (!string.IsNullOrEmpty(cps)) int.TryParse(cps, out codepage);
        }

        if (string.IsNullOrEmpty(real)) real = FindInstalled();
        if (string.IsNullOrEmpty(real) || !File.Exists(real))
        {
            Console.Error.WriteLine("v8shim: real 1cv8.exe not found; set \"real1cv8\" in " + cfgPath);
            return 1;
        }

        var args = new List<string>(Environment.GetCommandLineArgs());
        // Перший елемент — ім'я програми, але в різних хостах воно то присутнє, то ні.
        if (args.Count > 0 && LooksLikeProgramName(args[0])) args.RemoveAt(0);
        DebugLog("argv(" + args.Count + "): " + string.Join(" | ", args.ToArray()));

        // --- режим ibcmd: прозора передача ---
        string selfName = Path.GetFileNameWithoutExtension(typeof(V8Shim).Assembly.Location);
        if (!string.IsNullOrEmpty(selfName) && selfName.StartsWith("ibcmd", StringComparison.OrdinalIgnoreCase))
        {
            string realIb = Path.Combine(Path.GetDirectoryName(real), "ibcmd.exe");
            if (!File.Exists(realIb))
            {
                Console.Error.WriteLine("v8shim: real ibcmd.exe not found at " + realIb);
                return 1;
            }
            return Launch(realIb, args);
        }

        // --- розбір параметрів з'єднання ---
        string baseFile = null, baseSrv = null, usr = null, pwd = null;
        var kept = new List<string>();

        for (int i = 0; i < args.Count; i++)
        {
            string tok = args[i];
            string key = KeyOf(tok);
            if (key == null) { kept.Add(tok); continue; }

            string val = tok.Substring(key.Length);
            if (val.Length == 0 && i + 1 < args.Count) val = args[++i];
            val = Unquote(val);

            if (key == "/F") baseFile = val;
            else if (key == "/S") baseSrv = val;
            else if (key == "/N") usr = val;
            else pwd = val;
        }

        // --- автопідстановка облікових даних, якщо навичка їх не передала ---
        if (usr == null && !string.IsNullOrEmpty(autoUser) &&
            baseFile != null && !string.IsNullOrEmpty(autoBase) &&
            string.Equals(Norm(baseFile), Norm(autoBase), StringComparison.OrdinalIgnoreCase))
        {
            usr = autoUser;
            if (string.IsNullOrEmpty(pwd)) pwd = autoPwd ?? "";
        }

        bool haveBase = baseFile != null || baseSrv != null;
        bool haveCred = usr != null || pwd != null;

        string tmp = null;
        try
        {
            List<string> final;

            if (haveBase && haveCred)
            {
                tmp = Path.Combine(Path.GetTempPath(), "v8conn_" + Guid.NewGuid().ToString("N") + ".txt");
                Encoding enc = codepage > 0 ? Encoding.GetEncoding(codepage) : Encoding.Default;

                var sb = new StringBuilder();
                if (baseFile != null)
                {
                    sb.Append("Connect=File=\"").Append(baseFile).Append("\";\r\n");
                }
                else
                {
                    string srv = baseSrv, refn = null;
                    int k = baseSrv.LastIndexOf('/');
                    int k2 = baseSrv.LastIndexOf('\\');
                    if (k2 > k) k = k2;
                    if (k >= 0) { srv = baseSrv.Substring(0, k); refn = baseSrv.Substring(k + 1); }
                    sb.Append("Srvr=\"").Append(srv).Append("\";\r\n");
                    if (!string.IsNullOrEmpty(refn)) sb.Append("Ref=\"").Append(refn).Append("\";\r\n");
                }
                sb.Append("Usr=").Append(FileValue(usr)).Append(";\r\n");
                sb.Append("Pwd=").Append(FileValue(pwd)).Append(";\r\n");

                File.WriteAllText(tmp, sb.ToString(), enc);
                DebugLog("connection file:\r\n" + sb);

                // /@ ставимо одразу після режиму (DESIGNER / ENTERPRISE), як у перевіреному запуску
                final = new List<string>(kept);
                final.Insert(Math.Min(1, final.Count), RawMarker + "/@" + QuotePath(tmp));
            }
            else
            {
                final = new List<string>(args);
            }

            return Launch(real, final);
        }
        finally
        {
            if (tmp != null)
            {
                try { File.Delete(tmp); } catch { }
            }
        }
    }

    // ---------- запуск із прокачуванням виводу ----------

    private static int Launch(string exe, List<string> args)
    {
        var psi = new ProcessStartInfo
        {
            FileName = exe,
            Arguments = Join(args),
            UseShellExecute = false,
            // CreateNoWindow=false: дочірній процес успадковує консоль шима, а разом із нею
            // й кодову сторінку UTF-8. Із CREATE_NO_WINDOW консолі немає, і платформа
            // сама конвертує вивід у cp866, втрачаючи українські літери.
            CreateNoWindow = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true
        };
        DebugLog("exec: \"" + exe + "\" " + psi.Arguments);

        using (Process p = new Process())
        {
            p.StartInfo = psi;
            p.Start();

            Stream myOut = null, myErr = null;
            try { myOut = Console.OpenStandardOutput(); } catch { }
            try { myErr = Console.OpenStandardError(); } catch { }

            Thread to = StartPump(p.StandardOutput.BaseStream, myOut);
            Thread te = StartPump(p.StandardError.BaseStream, myErr);

            p.WaitForExit();
            if (to != null) to.Join();
            if (te != null) te.Join();
            return p.ExitCode;
        }
    }

    private static Thread StartPump(Stream from, Stream to)
    {
        if (from == null || to == null) return null;
        Thread t = new Thread(delegate()
        {
            try
            {
                byte[] buf = new byte[8192];
                int n;
                while ((n = from.Read(buf, 0, buf.Length)) > 0)
                {
                    to.Write(buf, 0, n);
                    to.Flush();
                }
            }
            catch { }
        });
        t.IsBackground = true;
        t.Start();
        return t;
    }

    // ---------- параметри ----------

    private static string KeyOf(string token)
    {
        if (token == null || token.Length < 2 || token[0] != '/') return null;
        char c = char.ToUpperInvariant(token[1]);
        if (c != 'F' && c != 'S' && c != 'N' && c != 'P') return null;
        // /Format, /Out тощо сюди не потрапляють; /Ff також відсіюється.
        // Увага: перевіряємо лише ЛАТИНСЬКІ літери — у зліпленого /NАдминенко
        // далі стоїть кирилична літера, і це значення, а не продовження ключа.
        if (token.Length > 2 && IsAsciiLetter(token[2])) return null;
        return "/" + c;
    }

    private static bool IsAsciiLetter(char ch)
    {
        return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z');
    }

    private static bool LooksLikeProgramName(string s)
    {
        if (string.IsNullOrEmpty(s)) return false;
        if (!s.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) return false;
        try
        {
            string self = typeof(V8Shim).Assembly.Location;
            if (!string.IsNullOrEmpty(self) && string.Equals(s, self, StringComparison.OrdinalIgnoreCase)) return true;
        }
        catch { }
        return File.Exists(s);
    }

    private static string Unquote(string v)
    {
        if (v == null) return null;
        v = v.Trim();
        if (v.Length >= 2 && v[0] == '"' && v[v.Length - 1] == '"') return v.Substring(1, v.Length - 2);
        if (v.Length >= 2 && v[0] == '\'' && v[v.Length - 1] == '\'') return v.Substring(1, v.Length - 2);
        return v;
    }

    private static string FileValue(string v)
    {
        if (string.IsNullOrEmpty(v)) return "";
        if (v.IndexOfAny(new[] { ' ', '\t', ';', '"' }) >= 0) return "\"" + v.Replace("\"", "\"\"") + "\"";
        return v;
    }

    private static string QuotePath(string p)
    {
        if (p.IndexOfAny(new[] { ' ', '\t' }) >= 0) return "\"" + p + "\"";
        return p;
    }

    private static string Norm(string p)
    {
        if (string.IsNullOrEmpty(p)) return p;
        try { return Path.GetFullPath(p).TrimEnd('\\', '/'); }
        catch { return p.TrimEnd('\\', '/'); }
    }

    // ---------- збірка командного рядка ----------

    private static string Join(List<string> tokens)
    {
        var sb = new StringBuilder();
        foreach (string t in tokens)
        {
            if (sb.Length > 0) sb.Append(' ');
            sb.Append(Quote(t));
        }
        return sb.ToString();
    }

    private static string Quote(string s)
    {
        if (s.Length > 0 && s[0] == RawMarker) return s.Substring(1); // уже в лапках
        if (s.Length == 0) return "\"\"";
        if (s.IndexOfAny(new[] { ' ', '\t' }) < 0) return s;
        return "\"" + s.Replace("\"", "\\\"") + "\"";
    }

    // ---------- допоміжне ----------

    private static string FindInstalled()
    {
        string best = null;
        Version bestV = null;
        foreach (string root in new[] { @"C:\Program Files\1cv8", @"C:\Program Files (x86)\1cv8" })
        {
            if (!Directory.Exists(root)) continue;
            foreach (string dir in Directory.GetDirectories(root))
            {
                string exe = Path.Combine(Path.Combine(dir, "bin"), "1cv8.exe");
                if (!File.Exists(exe)) continue;
                Version v;
                if (!Version.TryParse(Path.GetFileName(dir), out v)) v = new Version(0, 0);
                if (bestV == null || v > bestV) { bestV = v; best = exe; }
            }
        }
        return best;
    }

    private static string JsonValue(string json, string key)
    {
        Match m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"",
            RegexOptions.IgnoreCase);
        if (!m.Success) return null;
        return Regex.Unescape(m.Groups[1].Value);
    }

    private static void DebugLog(string text)
    {
        if (Environment.GetEnvironmentVariable("V8SHIM_LOG") == null) return;
        try
        {
            File.AppendAllText(Path.Combine(Path.GetTempPath(), "v8shim.log"),
                DateTime.Now.ToString("s") + " " + text + "\r\n", Encoding.UTF8);
        }
        catch { }
    }
}
