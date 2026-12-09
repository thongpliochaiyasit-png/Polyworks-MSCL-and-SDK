using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using MahrGauge.Core;
using MahrGauge.Plugin.Commands;
using MahrGauge.Plugin.Interop;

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
        public const string PluginName = "Mahr MarCom Gauge";        // first 31 chars are the plug-in's unique ID
        public const string MenuPath = "Mahr Gauge\\Mahr Gauge Panel...";   // own top-level menu, as in the CSharpCommands sample

        private readonly List<PluginCommand> _commands;
        private readonly EnumIndexer _cmdIndexer = new EnumIndexer();
        private IIMHost _host;
        private InspectorGateway _inspector;
        private Control _dispatcher;
        private MahrPanel _panel;
        private double _unitsFactor = 1.0;   // mm -> project units
        private bool _waiting;

        public MahrGaugePlugin()
        {
            Log = new PluginLog(System.IO.Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "MahrGaugePlugin", "plugin.log"));
            Hub = new GaugeHub();
            Hub.Log += (s, m) => Log.Write(m);
            Hub.ReadingReceived += OnReading;
            _commands = new List<PluginCommand>
            {
                new ConnectCommand(this),
                new ConnectGetCommand(this),
                new MeasureCommand(this),
                new MeasureTriggerCommand(this),
                new MeasureValuesGetCommand(this),
                new MeasureControlCommand(this),
                new PanelCommand(this),
            };
        }

        public PluginLog Log { get; }
        public GaugeHub Hub { get; }
        public PluginSettings Settings { get; private set; } = new PluginSettings();
        public double UnitsFactor => _unitsFactor;

        // ------------------------------------------------------------------ IIMPlugin

        public int PlgNameGet(out string name)
        {
            name = PluginName;
            return HResult.S_OK;
        }

        public int PlgVersionGet(ref int major, ref int minor, ref int dot)
        {
            major = 0; minor = 3; dot = 2;
            return HResult.S_OK;
        }

        public int Load(IIMHost host, out int returnVal)
        {
            returnVal = 0;
            try
            {
                // Only PolyWorks|Inspector: the plug-in needs IIMInspect to run MSCL.
                if (!(host is IIMInspect inspect))
                {
                    Log.Write("Load: host is not PolyWorks|Inspector, plug-in not loaded.");
                    return HResult.S_OK;
                }
                _host = host;
                _inspector = new InspectorGateway(inspect);
                host.HostNameGet(out string hostName);
                int ma = 0, mi = 0, dot = 0;
                host.HostVersionGet(ref ma, ref mi, ref dot);
                Log.Write($"Load: {PluginName} 0.3.2 in {hostName} {ma}.{mi}.{dot}");

                // Hidden control on the PolyWorks UI thread: gauge events arrive on serial/timer threads
                // and are marshalled here before any MSCL is executed.
                _dispatcher = new Control();
                _dispatcher.CreateControl();
                IntPtr unused = _dispatcher.Handle;

                ReloadSettings(connect: true);
                returnVal = 1;
            }
            catch (Exception ex)
            {
                Log.Write("Load failed: " + ex);
            }
            return HResult.S_OK;
        }

        public int Unload(out int returnVal)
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
            returnVal = 1;
            return HResult.S_OK;
        }

        // ------------------------------------------------------------------ IIMCommandEnum

        public int CmdsGetNb(out int count)
        {
            count = _commands.Count;
            return HResult.S_OK;
        }

        public int CmdGet(int number, out IIMCommand command)
        {
            int i = _cmdIndexer.ToIndex(number, _commands.Count);
            command = i >= 0 ? _commands[i] : null;
            return command != null ? HResult.S_OK : HResult.S_FALSE;
        }

        // ------------------------------------------------------------------ IIMUnitsUser

        public int UnitsScalingFactorSet(double scalingFactor)
        {
            if (scalingFactor > 0 && !double.IsInfinity(scalingFactor))
                _unitsFactor = scalingFactor;
            Log.Write("Units factor (mm -> project units): " + _unitsFactor.ToString("R", System.Globalization.CultureInfo.InvariantCulture));
            return HResult.S_OK;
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
            if (Hub.Source is KeyboardGaugeSource)
            {
                ShowPanel();
                _panel.FocusKeyboardInput();
            }
            Hub.Source.RequestValue();
            int t = timeoutMs > 0 ? timeoutMs : Settings.TimeoutMs;
            _waiting = true;
            _panel?.ShowWaiting(true);
            try
            {
                GaugeReading r = Hub.WaitForNext(after, TimeSpan.FromMilliseconds(t), Application.DoEvents,
                    () => (Control.ModifierKeys == Keys.None && IsEscapeDown()) || _panel?.CancelRequested == true);
                if (r == null)
                {
                    Log.Write("No value received (timeout " + t + " ms or cancelled).");
                    return null;
                }
                return ToProjectUnits(r);
            }
            finally
            {
                _waiting = false;
                _panel?.ShowWaiting(false);
            }
        }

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
            string err = _inspector?.Execute(cmd) ?? "Inspector not available.";
            Log.Write((err == null ? "OK  " : "FAILED  ") + cmd + (err == null ? string.Empty : "  -> " + err));
            return err == null;
        }

        public void ShowPanel()
        {
            if (_panel == null || _panel.IsDisposed)
                _panel = new MahrPanel(this);
            _panel.Show(new WindowWrapper(System.Diagnostics.Process.GetCurrentProcess().MainWindowHandle));
            _panel.Activate();
        }

        private void OnReading(object sender, GaugeReading r)
        {
            Log.Write($"Value #{r.Sequence}: {r}  (raw \"{r.Raw}\")");
            if (_dispatcher == null || !_dispatcher.IsHandleCreated)
                return;
            _dispatcher.BeginInvoke((Action)(() =>
            {
                _panel?.ShowReading(r);
                // Auto-apply only when no macro command is waiting for this value.
                if (!_waiting && Settings.AutoApplyToSelection)
                {
                    IList<string> ctrl = Mscl.SplitNames(Settings.DefaultControl);
                    if (ctrl.Count > 0)
                        ApplyToControl(ctrl, ToProjectUnits(r), null);
                    else
                        Log.Write("Auto-apply is on but no control name is set.");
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
