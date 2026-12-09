using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using MahrGauge.Core;
using MahrGauge.Plugin.Commands;
using IIMInspect = IMInspectLib.IIMInspect;
using IMPluginLib;

namespace MahrGauge.Plugin
{
    /// <summary>
    /// "Mahr MarCom Gauge" plug-in for PolyWorks|Inspector.
    /// PolyWorks creates this COM class, calls IIMPlugin::Load with the host, asks IIMCommandEnum for the
    /// MSCL commands and IIMUnitsUser for the units factor.
    /// </summary>
    [ComVisible(true)]
    [Guid(ClassGuid)]
    [ProgId(ProgIdText)]
    [ClassInterface(ClassInterfaceType.None)]
    public sealed class MahrGaugePlugin : IIMPlugin, IIMCommandEnum, IIMUnitsUser
    {
        public const string ClassGuid = "6B1E0C4A-3D52-4F7B-9A2E-5C8D7F01A3B9";
        public const string ProgIdText = "MahrGauge.PolyWorksPlugin";
        public const string PluginName = "Mahr MarCom Gauge";
        public const string Version = "0.7.0";        // first 31 chars are the plug-in's unique ID
        public const string MenuPath = "Mahr Gauge\\Mahr Gauge Panel...";   // own top-level menu, as in the CSharpCommands sample

        private readonly List<PluginCommand> _commands;
        private readonly EnumIndexer _cmdIndexer = new EnumIndexer();
        private IIMHost _host;
        private InspectorGateway _inspector;
        private Control _dispatcher;
        private MahrPanel _panel;
        private double _unitsFactor = 1.0;   // mm -> project units
        private volatile bool _waiting;
        private bool _applying;
        private int _uiThreadId;

        public MahrGaugePlugin()
        {
            Log = new PluginLog(System.IO.Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "MahrGaugePlugin", "plugin.log"));
            Hub = new GaugeHub();
            Hub.Log += (s, m) => Log.Write(m);
            Hub.ReadingReceived += OnReading;
            Log.Write("Created " + PluginName + " " + Version + " (" + typeof(MahrGaugePlugin).Assembly.Location + ")");
            _commands = new List<PluginCommand>
            {
                new ConnectCommand(this),
                new ConnectGetCommand(this),
                new MeasureCommand(this),
                new MeasureTriggerCommand(this),
                new MeasureValuesGetCommand(this),
                new MeasureControlCommand(this),
                new MeasureSequenceCommand(this),
                new PanelCommand(this),
            };
        }

        public PluginLog Log { get; }
        public GaugeHub Hub { get; }
        public PluginSettings Settings { get; private set; } = new PluginSettings();
        public double UnitsFactor => _unitsFactor;

        // ------------------------------------------------------------------ IIMPlugin

        public string PlgNameGet() => PluginName;

        // Obsolete since PolyWorks 2022 IR3 (no longer called), kept for the interface.
        public void PlgVersionGet(ref int major, ref int minor, ref int dot)
        {
            major = 0; minor = 7; dot = 0;
        }

        public int Load(IIMHost host)
        {
            try
            {
                if (host == null)
                    return 0;
                // Only PolyWorks|Inspector: the plug-in needs IIMInspect to run MSCL.
                if (!(host is IIMInspect inspect))
                {
                    Log.Write("Load: host is not PolyWorks|Inspector, plug-in not loaded.");
                    Marshal.ReleaseComObject(host);
                    return 0;
                }
                _host = host;
                _inspector = new InspectorGateway(inspect);
                string hostName = host.HostNameGet();
                int ma = 0, mi = 0, dot = 0;
                host.HostVersionGet(ref ma, ref mi, ref dot);
                Log.Write($"Load: {PluginName} {Version} in {hostName} {ma}.{mi}.{dot}");

                // Hidden control on the PolyWorks UI thread: gauge events arrive on serial/timer threads
                // and are marshalled here before any MSCL is executed.
                _uiThreadId = Thread.CurrentThread.ManagedThreadId;
                _dispatcher = new Control();
                _dispatcher.CreateControl();
                IntPtr unused = _dispatcher.Handle;

                ReloadSettings(connect: true);
                return 1;
            }
            catch (Exception ex)
            {
                Log.Write("Load failed: " + ex);
                return 0;
            }
        }

        public int Unload()
        {
            try
            {
                _panel?.Close();
                _panel = null;
                Hub.Dispose();
                _dispatcher?.Dispose();
                _dispatcher = null;
                if (_host != null)
                {
                    Marshal.ReleaseComObject(_host);
                    _host = null;
                }
                Log.Write("Unload");
            }
            catch (Exception ex)
            {
                Log.Write("Unload: " + ex.Message);
            }
            return 1;
        }

        // ------------------------------------------------------------------ IIMCommandEnum

        public int CmdsGetNb() => _commands.Count;

        public void CmdGet(int number, out IIMCommand command)
        {
            int i = _cmdIndexer.ToIndex(number, _commands.Count);
            command = i >= 0 ? _commands[i] : null;
        }

        // ------------------------------------------------------------------ IIMUnitsUser

        public void UnitsScalingFactorSet(double scalingFactor)
        {
            if (scalingFactor > 0 && !double.IsInfinity(scalingFactor))
                _unitsFactor = scalingFactor;
            Log.Write("Units factor (mm -> project units): " + _unitsFactor.ToString("R", System.Globalization.CultureInfo.InvariantCulture));
        }

        // ------------------------------------------------------------------ used by commands and panel

        public double ToProjectUnits(GaugeReading r) => r.ToMillimeters(Settings.DeviceUnits) * _unitsFactor;

        /// <summary>Reads settings.ini again, rebuilds the source and reconnects if asked.</summary>
        public void ReloadSettings(bool connect)
        {
            Settings = PluginSettings.Load(PluginSettings.DefaultPath);
            if (!System.IO.File.Exists(PluginSettings.DefaultPath))
                Settings.Save(PluginSettings.DefaultPath);      // write defaults so the file can be edited
            ApplySettings(Settings, connect);
        }

        public void ApplySettings(PluginSettings s, bool connect)
        {
            Settings = s;
            Hub.ChannelFilter = s.ChannelFilter > 0 ? (int?)s.ChannelFilter : null;
            Hub.FieldColumn = s.TextColumn;
            IGaugeSource src;
            switch (s.Source)
            {
                case SourceKind.TextFile: src = new TextFileGaugeSource(s.TextFilePath); break;
                case SourceKind.Simulated: src = new SimulatedGaugeSource(s.SimulatedNominal); break;
                case SourceKind.Keyboard: src = new KeyboardGaugeSource(); break;
                default: src = new SerialGaugeSource(s); break;
            }
            Hub.SetSource(src);
            Log.Write("Source: " + src.Description);
            if (s.Source == SourceKind.TextFile && !System.IO.File.Exists(s.TextFilePath))
                Log.Write("Text file does not exist yet; waiting for MarCom to create it: " + s.TextFilePath);
            if (connect && s.AutoConnect)
                SetConnected(true);
            _panel?.RefreshState();
        }

        public bool SetConnected(bool on)
        {
            try
            {
                if (on) Hub.Connect(); else Hub.Disconnect();
                _panel?.RefreshState();
                return true;
            }
            catch (Exception ex)
            {
                Log.Write((on ? "Connect" : "Disconnect") + " failed: " + ex.Message);
                _panel?.RefreshState();
                return false;
            }
        }

        /// <summary>
        /// Waits for the next value (keeps the PolyWorks window responsive). Returns the value in project
        /// units, or null on timeout / not connected / Esc.
        /// </summary>
        public double? WaitForValue(int timeoutMs)
        {
            if (!Hub.IsConnected && !SetConnected(true))
                return null;
            long after = Hub.Sequence;
            bool onUi = IsUiThread;
            int t = timeoutMs > 0 ? timeoutMs : Settings.TimeoutMs;
            Log.Write($"Waiting for a value (timeout {t} ms, thread {Thread.CurrentThread.ManagedThreadId}, " +
                      (onUi ? "PolyWorks UI thread" : "not the UI thread") + "). Esc cancels.");
            if (Hub.Source is KeyboardGaugeSource)
                { ShowPanel(); OnUi(() => _panel?.FocusKeyboardInput()); }
            Hub.Source.RequestValue();
            _waiting = true;
            OnUi(() => _panel?.ShowWaiting(true));
            try
            {
                // Pump PolyWorks messages only when waiting on its UI thread; on another thread the UI is free.
                GaugeReading r = Hub.WaitForNext(after, TimeSpan.FromMilliseconds(t), onUi ? (Action)Application.DoEvents : null,
                    () => IsEscapeDown() || _panel?.CancelRequested == true);
                if (r == null)
                {
                    Log.Write("No value received (timeout " + t + " ms or cancelled).");
                    return null;
                }
                Log.Write("Value received: " + r.Value.ToString(System.Globalization.CultureInfo.InvariantCulture));
                return ToProjectUnits(r);
            }
            finally
            {
                _waiting = false;
                OnUi(() => _panel?.ShowWaiting(false));
            }
        }

        /// <summary>Objects measured one by one (each value goes to the next object).</summary>
        public MeasureSequence Sequence { get; } = new MeasureSequence();

        /// <summary>Objects typed in the panel; when empty, the tree-view selection is used.</summary>
        public IList<string> ManualObjects { get; set; } = new List<string>();

        /// <summary>The objects to step through: the panel list, else the current tree-view selection.</summary>
        public IList<string> TargetObjects()
        {
            if (ManualObjects.Count > 0)
                return ManualObjects;
            return _inspector?.SelectedObjectNames(Log.Write);
        }

        /// <summary>
        /// Sends the value to the current object of the sequence and moves to the next one. A different
        /// selection (or panel list) starts a new sequence from its first object.
        /// </summary>
        public bool ApplyToNextObject(IList<string> controls, double valueProjectUnits)
        {
            IList<string> targets = TargetObjects();
            if (targets == null)
            {
                Log.Write("Could not read the selected objects; type the object names in the panel (Objects in order).");
                return false;
            }
            if (targets.Count == 0)
            {
                Log.Write("No object selected.");
                return false;
            }
            if (!Sequence.IsActive || !Sequence.IsSameList(targets))
            {
                Sequence.Start(targets);
                Log.Write("Step through " + targets.Count + " object(s): " + string.Join(", ", targets));
            }
            if (Sequence.IsDone)
            {
                Log.Write("All " + Sequence.Objects.Count + " objects already have a value. Press Restart, or select other objects.");
                _panel?.RefreshSequence();
                return false;
            }
            string obj = Sequence.Current;
            if (!SerialAllowed(obj, Hub.Last?.Serial))
                return false;
            bool ok = ApplyToControl(controls, valueProjectUnits, new[] { obj });
            if (ok)
                Sequence.Next();
            Log.Write(Sequence.Describe());
            _panel?.RefreshSequence();
            return ok;
        }

        private readonly object _gaugeLock = new object();
        private GaugeDialogFiller _gauge;

        public GaugeDialogFiller Gauge => _gauge ?? (_gauge = new GaugeDialogFiller(Log.Write));

        private void FillGauge(double value, string serial)
        {
            lock (_gaugeLock)
            {
                try
                {
                    string obj = Gauge.CurrentObjectName();
                    if (!string.IsNullOrEmpty(obj) && !SerialAllowed(obj, serial))
                        return;
                    Gauge.Fill(value, out _);
                }
                catch (Exception ex) { Log.Write("Gauge fill failed: " + ex.Message); }
            }
        }

        /// <summary>
        /// Checks the object's "Gauge S/N" custom property (if set) against the serial number of the reading.
        /// Safe from any thread (the MSCL query runs on the PolyWorks UI thread).
        /// </summary>
        public bool SerialAllowed(string objectName, string serial)
        {
            string required = RequiredSerial(objectName);
            if (string.IsNullOrEmpty(required))
                return true;
            if (string.Equals(required, serial, StringComparison.OrdinalIgnoreCase))
            {
                OnUi(() => _panel?.ShowSerialCheck(true, objectName + ": gauge S/N " + serial + " OK"));
                return true;
            }
            string msg = "WRONG GAUGE for " + objectName + ": needs S/N " + required +
                         ", got " + (string.IsNullOrEmpty(serial) ? "no S/N" : "S/N " + serial) + ". Value not used.";
            Log.Write(msg);
            System.Media.SystemSounds.Hand.Play();
            OnUi(() => { ShowPanel(); _panel?.ShowSerialCheck(false, msg); });
            return false;
        }

        private string RequiredSerial(string objectName)
        {
            string prop = Settings.SerialProperty;
            string body = "TREEVIEW OBJECT PROPERTIES CUSTOM GET ( " + Mscl.Quote(prop) + ", mahr_sn, " + Mscl.Quote(objectName) + " )";
            IList<string> v = null;
            string err = null;
            Action q = () => v = _inspector?.QueryStrings(body, "mahr_sn", out err);
            if (IsUiThread || _dispatcher == null || !_dispatcher.IsHandleCreated) q();
            else _dispatcher.Invoke(q);
            return v != null && v.Count > 0 ? v[0].Trim() : null;   // property missing or empty = no lock
        }

        /// <summary>Writes the serial number into the "Gauge S/N" property of the selected objects (empty = unlock). UI thread.</summary>
        public void LockSelection(string serial)
        {
            string prop = Settings.SerialProperty;
            _inspector?.Execute("EDIT OBJECT CUSTOM_PROPERTIES ADD ( { " + Mscl.Quote(prop) + " } )");   // fails harmlessly if it exists
            ApplyMscl("TREEVIEW OBJECT PROPERTIES CUSTOM ( " + Mscl.Quote(prop) + ", " + Mscl.Quote(serial ?? string.Empty) + " )");
        }

        /// <summary>Logs the controls of the open Gauge dialog (diagnostics), off the UI thread.</summary>
        public void LogGaugeDialog() =>
            ThreadPool.QueueUserWorkItem(_ =>
            {
                try { Log.Write(Gauge.Describe()); }
                catch (Exception ex) { Log.Write("Gauge dialog: " + ex.Message); }
            });

        /// <summary>Starts PolyWorks' Gauge on the selected objects (automatic viewpoint on). UI thread.</summary>
        public void StartGauge()
        {
            if (!Hub.IsConnected) SetConnected(true);
            ApplyMscl("GAUGE DISPLAY AUTOMATIC_VIEWPOINT ( \"On\" )");
            ApplyMscl("MEASURE OBJECT GAUGE ( )");
        }

        private bool ApplyMscl(string cmd)
        {
            string err = _inspector?.Execute(cmd) ?? "Inspector not available.";
            Log.Write((err == null ? "OK  " : "FAILED  ") + cmd + (err == null ? string.Empty : "  -> " + err));
            return err == null;
        }

        public void RefreshPanelSequence() => _panel?.RefreshSequence();

        private bool IsUiThread => _uiThreadId == Thread.CurrentThread.ManagedThreadId;

        /// <summary>Runs UI work on the PolyWorks UI thread (now if already there, else queued).</summary>
        private void OnUi(Action a)
        {
            if (IsUiThread || _dispatcher == null || !_dispatcher.IsHandleCreated) { a(); return; }
            _dispatcher.BeginInvoke(a);
        }

        /// <summary>Set while a MAHR command runs: values are then not auto-applied (no MSCL during a command).</summary>
        internal int CommandDepth;

        /// <summary>MEASURE CONTROL MEASURED on the named objects (or the selection). Must run on the UI thread.</summary>
        public bool ApplyToControl(IList<string> controls, double valueProjectUnits, IList<string> objects)
        {
            string cmd;
            try
            {
                cmd = Mscl.ControlMeasured(controls, valueProjectUnits, objects);
            }
            catch (ArgumentException ex)
            {
                Log.Write(ex.Message);
                return false;
            }
            if (_applying)
            {
                Log.Write("Skipped (another MSCL command from the plug-in is still running): " + cmd);
                return false;
            }
            Log.Write("Running: " + cmd);
            string err;
            _applying = true;
            try { err = _inspector?.Execute(cmd) ?? "Inspector not available."; }
            finally { _applying = false; }
            Log.Write((err == null ? "OK  " : "FAILED  ") + cmd + (err == null ? string.Empty : "  -> " + err));
            return err == null;
        }

        public void ShowPanel()
        {
            if (!IsUiThread && _dispatcher != null && _dispatcher.IsHandleCreated)
            {
                _dispatcher.Invoke((Action)ShowPanel);
                return;
            }
            if (_panel == null || _panel.IsDisposed)
                _panel = new MahrPanel(this);
            _panel.Show(new WindowWrapper(System.Diagnostics.Process.GetCurrentProcess().MainWindowHandle));
            _panel.Activate();
        }

        private void OnReading(object sender, GaugeReading r)
        {
            Log.Write($"Value #{r.Sequence}: {r}  (raw \"{r.Raw}\")");
            if (Settings.FillGaugeDialog && !_waiting)
            {
                double v = ToProjectUnits(r);
                // UI Automation must not run on the PolyWorks UI thread.
                ThreadPool.QueueUserWorkItem(_ => FillGauge(v, r.Serial));
                if (_dispatcher != null && _dispatcher.IsHandleCreated)
                    _dispatcher.BeginInvoke((Action)(() => _panel?.ShowReading(r)));
                return;
            }
            if (_dispatcher == null || !_dispatcher.IsHandleCreated)
                return;
            _dispatcher.BeginInvoke((Action)(() =>
            {
                _panel?.ShowReading(r);
                // Auto-apply only when no macro command is waiting for this value.
                // Never while a MAHR command or another apply is running: MSCL must not run inside a command.
                if (!_waiting && CommandDepth == 0 && !_applying && Settings.AutoApplyToSelection)
                {
                    IList<string> ctrl = Mscl.SplitNames(Settings.DefaultControl);
                    if (ctrl.Count == 0)
                        Log.Write("Auto-apply is on but no control name is set.");
                    else if (Settings.OneObjectPerValue)
                        ApplyToNextObject(ctrl, ToProjectUnits(r));
                    else
                        ApplyToControl(ctrl, ToProjectUnits(r), null);
                }
            }));
        }

        [DllImport("user32.dll")]
        private static extern short GetAsyncKeyState(int vKey);

        private static bool IsEscapeDown() => (GetAsyncKeyState(0x1B) & 0x8000) != 0;

        private sealed class WindowWrapper : IWin32Window
        {
            public WindowWrapper(IntPtr handle) { Handle = handle; }
            public IntPtr Handle { get; }
        }
    }
}
