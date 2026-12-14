// IitSign - підпис даних особистим ключем ІІТ через EUSignCP.dll (задача №2875, механізм УЕП).
// Збирається 32-бітним (x86): EUSignCP.dll з «ІІТ Користувач ЦСК-1» 32-бітна.
//
// Виклик:  IitSign.exe sign <ключ> <дані> <підпис.p7s> [тип] [tsp]      пароль ключа - з першого рядка stdin
//   пароль: у змінній IITSIGN_PASSWORD, або рядок "b64:<UTF-8 у base64>" чи звичайний текст у stdin
//          IitSign.exe check                                         перевірка бібліотеки
//   тип: BES | T (за замовчанням) | C | XLONG;  [tsp] - адреса TSP-сервера ЦСК хост[:порт] (інакше беруться налаштування бібліотеки)
// Код повернення: 0 успіх; 2 невірний пароль чи пошкоджений ключ; 3 бібліотека/налаштування; 4 помилка підпису; 1 інше.
// Повідомлення про помилку - у stderr одним рядком "CODE=<hex>; <опис>".
//
// Функції беруться за іменами експорту EUSignCP.dll (EUInitialize, EUCtxSignData ...),
// прототипи - з додатка А («Інтерфейс програмування мовою C++»).
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

static class IitSign
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr LoadLibraryW(string path);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool SetDllDirectoryW(string path);
    [DllImport("kernel32.dll", CharSet = CharSet.Ansi)]
    static extern IntPtr GetProcAddress(IntPtr h, string name);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint InitializeFn();
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void FinalizeFn();
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void SetUIModeFn(int ui);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate IntPtr GetErrorDescFn(uint err);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void FreeMemoryFn(IntPtr p);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint CtxCreateFn(out IntPtr ctx);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void CtxFreeFn(IntPtr ctx);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint SetRuntimeParameterFn([MarshalAs(UnmanagedType.LPStr)] string name, IntPtr value, uint len);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint CtxReadPrivateKeyBinaryFn(IntPtr ctx, byte[] key, uint keyLen, [MarshalAs(UnmanagedType.LPStr)] string password, out IntPtr keyCtx, IntPtr info);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate void CtxFreePrivateKeyFn(IntPtr keyCtx);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint CtxSignDataFn(IntPtr keyCtx, uint algo, byte[] data, uint dataLen, int external, int appendCert, out IntPtr sign, out uint signLen);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint GetModeSettingsFn(out int offline);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint GetTSPSettingsFn(out int use, StringBuilder addr, StringBuilder port);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate uint SetTSPSettingsFn(int use, [MarshalAs(UnmanagedType.LPStr)] string addr, [MarshalAs(UnmanagedType.LPStr)] string port);
    static string ErrFile;
    static IntPtr lib;

    static T Fn<T>(string name) where T : class
    {
        IntPtr p = GetProcAddress(lib, name);
        if (p == IntPtr.Zero) throw new Exception("у EUSignCP.dll немає " + name);
        return (T)(object)Marshal.GetDelegateForFunctionPointer(p, typeof(T));
    }

    static string Desc(uint code)
    {
        try
        {
            IntPtr p = Fn<GetErrorDescFn>("EUGetErrorDesc")(code);
            return p == IntPtr.Zero ? "" : Marshal.PtrToStringAnsi(p);
        }
        catch { return ""; }
    }

    static int Fail(int exitCode, uint code, string text)
    {
        string d = Desc(code);
        string msg = "CODE=0x" + code.ToString("X") + "; " + (string.IsNullOrEmpty(d) ? text : text + ": " + d);
        Console.Error.WriteLine(msg);
        if (ErrFile != null) try { File.WriteAllText(ErrFile, msg, new UTF8Encoding(false)); } catch { }
        return exitCode;
    }

    static string LibDir()
    {
        string[] roots = { Environment.GetEnvironmentVariable("ProgramFiles(x86)"), Environment.GetEnvironmentVariable("ProgramFiles") };
        foreach (string r in roots)
        {
            if (string.IsNullOrEmpty(r)) continue;
            string d = Path.Combine(r, @"Institute of Informational Technologies\Certificate Authority-1.3\End User");
            if (File.Exists(Path.Combine(d, "EUSignCP.dll"))) return d;
        }
        return null;
    }

    static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        try
        {
            if (IntPtr.Size != 4) { Console.Error.WriteLine("CODE=0x0; потрібен 32-бітний процес"); return 3; }
            if (args.Length < 1) { Console.Error.WriteLine("CODE=0x0; використання: IitSign sign <ключ> <дані> <підпис> [BES|T|C|XLONG] | check"); return 1; }

            string dir = LibDir();
            if (dir == null) { Console.Error.WriteLine("CODE=0x0; бібліотеку EUSignCP.dll не знайдено (потрібен «ІІТ Користувач ЦСК-1»)"); return 3; }
            SetDllDirectoryW(dir);
            lib = LoadLibraryW(Path.Combine(dir, "EUSignCP.dll"));
            if (lib == IntPtr.Zero) { Console.Error.WriteLine("CODE=0x0; не вдалося завантажити EUSignCP.dll, помилка Windows " + Marshal.GetLastWin32Error()); return 3; }

            // без діалогових вікон: помилки повертаються кодами
            Fn<SetUIModeFn>("EUSetUIMode")(0);
            uint rc = Fn<InitializeFn>("EUInitialize")();
            if (rc != 0) return Fn_Fail3(rc);

            try
            {
                if (args[0] == "check")
                {
                    int off; Fn<GetModeSettingsFn>("EUGetModeSettings")(out off);
                    int use; StringBuilder ad = new StringBuilder(512), po = new StringBuilder(64);
                    Fn<GetTSPSettingsFn>("EUGetTSPSettings")(out use, ad, po);
                    Console.WriteLine("OK offline=" + off + " tsp=" + use + " " + ad + ":" + po);
                    return 0;
                }
                if (args[0] != "sign" || args.Length < 4) { Console.Error.WriteLine("CODE=0x0; неправильні параметри"); return 1; }
                ErrFile = args[3] + ".err";
                return Sign(args);
            }
            finally { Fn<FinalizeFn>("EUFinalize")(); }
        }
        catch (Exception e)
        {
            Console.Error.WriteLine("CODE=0x0; " + e.GetType().Name + ": " + e.Message);
            return 1;
        }
    }

    static string[] FindTsp(string issuer, string issuerCN)
    {
        try
        {
            string f = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "CAs.json");
            if (!File.Exists(f)) return null;
            var ser = new System.Web.Script.Serialization.JavaScriptSerializer();
            var list = ser.Deserialize<System.Collections.Generic.List<System.Collections.Generic.Dictionary<string, object>>>(File.ReadAllText(f, Encoding.UTF8));
            foreach (var ca in list)
            {
                object cns;
                if (!ca.TryGetValue("issuerCNs", out cns)) continue;
                foreach (object cn in (System.Collections.IEnumerable)cns)
                {
                    string c = Convert.ToString(cn);
                    if (c.Length > 0 && (issuerCN.IndexOf(c, StringComparison.OrdinalIgnoreCase) >= 0 || c.IndexOf(issuerCN, StringComparison.OrdinalIgnoreCase) >= 0 && issuerCN.Length > 3
                        || issuer.Length > 3 && c.IndexOf(issuer, StringComparison.OrdinalIgnoreCase) >= 0))
                    {
                        object addr, port;
                        if (!ca.TryGetValue("tspAddress", out addr) || string.IsNullOrEmpty(Convert.ToString(addr))) return null;
                        ca.TryGetValue("tspAddressPort", out port);
                        return new string[] { Convert.ToString(addr), string.IsNullOrEmpty(Convert.ToString(port)) ? "80" : Convert.ToString(port) };
                    }
                }
            }
        }
        catch { }
        return null;
    }

    static int Fn_Fail3(uint rc) { return Fail(3, rc, "Initialize"); }

    static int Sign(string[] a)
    {
        string password = Environment.GetEnvironmentVariable("IITSIGN_PASSWORD");
        if (password == null) password = Console.In.ReadLine() ?? "";
        // з клієнта 1С пароль надходить як "b64:<UTF-8 у base64>", щоб не залежати від кодування каналу
        if (password.StartsWith("b64:")) password = Encoding.UTF8.GetString(Convert.FromBase64String(password.Substring(4).Trim()));
        byte[] key = File.ReadAllBytes(a[1]);
        byte[] data = File.ReadAllBytes(a[2]);
        uint signType = 4; // CAdES-T
        if (a.Length > 4)
        {
            switch (a[4].ToUpperInvariant())
            {
                case "BES": signType = 1; break;
                case "T": signType = 4; break;
                case "C": signType = 8; break;
                case "XLONG": signType = 16; break;
                default: Console.Error.WriteLine("CODE=0x0; невідомий тип підпису " + a[4]); return 1;
            }
        }

        IntPtr ctx = IntPtr.Zero, keyCtx = IntPtr.Zero, sign = IntPtr.Zero;
        try
        {
            if (a.Length > 5 && a[5].Length > 0)
            {
                // адреса TSP-сервера ЦСК: хост[:порт]
                string[] hp = a[5].Split(new char[] { ':' });
                uint rt = Fn<SetTSPSettingsFn>("EUSetTSPSettings")(1, hp[0], hp.Length > 1 ? hp[1] : "80");
                if (rt != 0) return Fail(3, rt, "SetTSPSettings");
            }
            uint rc = Fn<CtxCreateFn>("EUCtxCreate")(out ctx);
            if (rc != 0) return Fail(3, rc, "CtxCreate");

            IntPtr pType = Marshal.AllocHGlobal(4);
            Marshal.WriteInt32(pType, (int)signType);
            rc = Fn<SetRuntimeParameterFn>("EUSetRuntimeParameter")("SignType", pType, 4);
            Marshal.FreeHGlobal(pType);
            if (rc != 0) return Fail(3, rc, "SetRuntimeParameter(SignType)");

            IntPtr info = Marshal.AllocHGlobal(256);
            for (int i = 0; i < 256; i++) Marshal.WriteByte(info, i, 0);
            rc = Fn<CtxReadPrivateKeyBinaryFn>("EUCtxReadPrivateKeyBinary")(ctx, key, (uint)key.Length, password, out keyCtx, info);
            string issuer = "", issuerCN = "";
            if (rc == 0)
            {
                IntPtr p1 = Marshal.ReadIntPtr(info, 4), p2 = Marshal.ReadIntPtr(info, 8);
                issuer = p1 == IntPtr.Zero ? "" : Marshal.PtrToStringAnsi(p1);
                issuerCN = p2 == IntPtr.Zero ? "" : Marshal.PtrToStringAnsi(p2);
            }
            if (rc != 0) return Fail(2, rc, "Ключ не прочитано (невірний пароль або пошкоджений ключ)");
            if (!(a.Length > 5 && a[5].Length > 0) && signType != 1)
            {
                // TSP-сервер ЦСК, що видав сертифікат, - за CAs.json (файл від ІІТ лежить поряд з програмою)
                string[] t = FindTsp(issuer, issuerCN);
                if (t == null) return Fail(3, 0, "TSP-сервер ЦСК «" + issuer + "» не знайдено в CAs.json; вкажіть адресу параметром");
                uint rt = Fn<SetTSPSettingsFn>("EUSetTSPSettings")(1, t[0], t[1]);
                if (rt != 0) return Fail(3, rt, "SetTSPSettings");
            }

            uint signLen;
            // 1 = ДСТУ 4145-2002 з ГОСТ 34.311-95; зовнішній (detached) підпис з сертифікатом підписувача
            rc = Fn<CtxSignDataFn>("EUCtxSignData")(keyCtx, 1, data, (uint)data.Length, 1, 1, out sign, out signLen);
            if (rc != 0) return Fail(4, rc, "Підпис не сформовано");

            byte[] outBytes = new byte[signLen];
            Marshal.Copy(sign, outBytes, 0, (int)signLen);
            File.WriteAllBytes(a[3], outBytes);
            Console.WriteLine("OK " + signLen);
            return 0;
        }
        finally
        {
            if (sign != IntPtr.Zero) Fn<FreeMemoryFn>("EUFreeMemory")(sign);
            if (keyCtx != IntPtr.Zero) Fn<CtxFreePrivateKeyFn>("EUCtxFreePrivateKey")(keyCtx);
            if (ctx != IntPtr.Zero) Fn<CtxFreeFn>("EUCtxFree")(ctx);
        }
    }
}





