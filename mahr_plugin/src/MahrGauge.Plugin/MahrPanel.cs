using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO.Ports;
using System.Linq;
using System.Windows.Forms;
using MahrGauge.Core;

namespace MahrGauge.Plugin
{
    /// <summary>
    /// Floating panel: connection, live value, "send to selected objects", settings and log.
    /// Built in code (no designer file) so the project stays small.
    /// </summary>
    public sealed class MahrPanel : Form
    {
        private readonly MahrGaugePlugin _plugin;
        private readonly Label _status = new Label { AutoSize = true };
        private readonly Button _connect = new Button { Width = 110 };
        private readonly Button _request = new Button { Text = "Request value", Width = 110 };
        private readonly Label _value = new Label { Text = "—", AutoSize = false, Height = 56, Dock = DockStyle.Top, TextAlign = ContentAlignment.MiddleCenter, Font = new Font("Segoe UI", 26f, FontStyle.Bold) };
        private readonly Label _waiting = new Label { Text = "Waiting for gauge…  (Esc = cancel)", AutoSize = true, ForeColor = Color.DarkOrange, Visible = false };
        private readonly TextBox _control = new TextBox { Width = 220 };
        private readonly CheckBox _gaugeMode = new CheckBox { Text = "Gauge mode: fill the Gauge dialog and press Create", AutoSize = true, Font = new Font("Segoe UI", 9f, FontStyle.Bold) };
        private readonly Button _startGauge = new Button { Text = "Start Gauge on selection", Width = 170 };
        private readonly Label _serial = new Label { AutoSize = true, Text = "Gauge S/N: —" };
        private readonly Label _serialCheck = new Label { AutoSize = true, MaximumSize = new Size(460, 0), Font = new Font("Segoe UI", 10f, FontStyle.Bold), Visible = false };
        private readonly Button _lock = new Button { Text = "Lock selected objects to this S/N", Width = 220 };
        private readonly Button _unlock = new Button { Text = "Unlock", Width = 70 };
        private readonly Button _dumpGauge = new Button { Text = "Log Gauge dialog", Width = 120 };
        private readonly CheckBox _autoApply = new CheckBox { Text = "Send each value to the selected objects", AutoSize = true };
        private readonly CheckBox _oneByOne = new CheckBox { Text = "One object per value (step through the selection)", AutoSize = true };
        private readonly TextBox _objects = new TextBox { Width = 300 };
        private readonly Label _seq = new Label { AutoSize = true, ForeColor = Color.SteelBlue, Font = new Font("Segoe UI", 10f, FontStyle.Bold) };
        private readonly Button _seqBack = new Button { Text = "◀ Back", Width = 70 };
        private readonly Button _seqSkip = new Button { Text = "Skip ▶", Width = 70 };
        private readonly Button _seqRestart = new Button { Text = "Restart", Width = 70 };
        private readonly Button _applyLast = new Button { Text = "Send last value to selection", Width = 200 };
        private readonly Button _cancel = new Button { Text = "Cancel wait", Width = 100, Visible = false };

        private readonly ComboBox _source = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 140 };
        private readonly ComboBox _port = new ComboBox { Width = 90 };
        private readonly ComboBox _baud = new ComboBox { Width = 90 };
        private readonly TextBox _requestString = new TextBox { Width = 90 };
        private readonly TextBox _file = new TextBox { Width = 250 };
        private readonly Button _browse = new Button { Text = "...", Width = 30 };
        private readonly NumericUpDown _column = new NumericUpDown { Minimum = 0, Maximum = 99, Width = 60 };
        private readonly TextBox _keyboard = new TextBox { Width = 160 };
        private readonly ComboBox _units = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 110 };
        private readonly NumericUpDown _channel = new NumericUpDown { Minimum = 0, Maximum = 999, Width = 60 };
        private readonly NumericUpDown _timeout = new NumericUpDown { Minimum = 1, Maximum = 3600, Width = 60 };
        private readonly TextBox _nominal = new TextBox { Width = 70 };
        private readonly Button _save = new Button { Text = "Save && reconnect", Width = 130 };
        private readonly ListBox _log = new ListBox { Dock = DockStyle.Fill, IntegralHeight = false, HorizontalScrollbar = true, Font = new Font("Consolas", 8.5f) };

        public MahrPanel(MahrGaugePlugin plugin)
        {
            _plugin = plugin;
            Text = MahrGaugePlugin.PluginName;
            FormBorderStyle = FormBorderStyle.SizableToolWindow;
            StartPosition = FormStartPosition.CenterScreen;
            ShowInTaskbar = false;
            Size = new Size(520, 840);
            MinimumSize = new Size(440, 640);
            Font = new Font("Segoe UI", 9f);

            BuildLayout();
            LoadSettingsIntoControls();
            RefreshState();
            foreach (string line in _plugin.Log.Recent.Skip(Math.Max(0, _plugin.Log.Recent.Count - 100)))
                _log.Items.Add(line);
            _plugin.Log.LineAdded += OnLogLine;
            FormClosed += (s, e) => _plugin.Log.LineAdded -= OnLogLine;
            GaugeReading last = _plugin.Hub.Last;
            if (last != null) ShowReading(last);
        }

        public bool CancelRequested { get; private set; }

        private void BuildLayout()
        {
            var top = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, Padding = new Padding(6) };
            top.Controls.AddRange(new Control[] { _connect, _request, _status });

            var apply = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, FlowDirection = FlowDirection.TopDown, Padding = new Padding(6) };
            var ctrlRow = new FlowLayoutPanel { AutoSize = true };
            ctrlRow.Controls.Add(new Label { Text = "Control name(s):", AutoSize = true, Margin = new Padding(0, 6, 4, 0) });
            ctrlRow.Controls.Add(_control);
            var btnRow = new FlowLayoutPanel { AutoSize = true };
            btnRow.Controls.AddRange(new Control[] { _applyLast, _cancel });
            var kbRow = new FlowLayoutPanel { AutoSize = true };
            kbRow.Controls.Add(new Label { Text = "Keyboard input:", AutoSize = true, Margin = new Padding(0, 6, 4, 0) });
            kbRow.Controls.Add(_keyboard);
            kbRow.Controls.Add(new Label { Text = "(click here, then F2 / DATA)", AutoSize = true, ForeColor = Color.Gray, Margin = new Padding(4, 6, 0, 0) });
            var objRow = new FlowLayoutPanel { AutoSize = true };
            objRow.Controls.Add(new Label { Text = "Objects in order:", AutoSize = true, Margin = new Padding(0, 6, 4, 0) });
            objRow.Controls.Add(_objects);
            var seqRow = new FlowLayoutPanel { AutoSize = true };
            seqRow.Controls.AddRange(new Control[] { _seqBack, _seqSkip, _seqRestart, _seq });
            var gaugeRow = new FlowLayoutPanel { AutoSize = true };
            gaugeRow.Controls.AddRange(new Control[] { _startGauge, _dumpGauge });
            var lockRow = new FlowLayoutPanel { AutoSize = true };
            lockRow.Controls.AddRange(new Control[] { _serial, _lock, _unlock });
            apply.Controls.AddRange(new Control[] { _waiting, _serialCheck, _gaugeMode, gaugeRow, lockRow,
                new Label { Text = "Other mode (gauge mode off): set the measured value of a control", AutoSize = true, ForeColor = Color.Gray },
                kbRow, ctrlRow, _autoApply, _oneByOne, objRow,
                new Label { Text = "(empty = objects selected in the tree view; separate names with ';')", AutoSize = true, ForeColor = Color.Gray },
                seqRow, btnRow });

            var settings = new GroupBox { Text = "Settings", Dock = DockStyle.Top, Height = 215 };
            var grid = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 4, AutoSize = true, Padding = new Padding(4) };
            void Row(string a, Control ca, string b, Control cb)
            {
                grid.Controls.Add(new Label { Text = a, AutoSize = true, Margin = new Padding(0, 6, 4, 0) });
                grid.Controls.Add(ca);
                grid.Controls.Add(new Label { Text = b ?? string.Empty, AutoSize = true, Margin = new Padding(8, 6, 4, 0) });
                grid.Controls.Add(cb ?? new Label());
            }
            Row("Source", _source, "Units if none", _units);
            Row("COM port", _port, "Baud", _baud);
            Row("Request string", _requestString, "Channel (0=all)", _channel);
            Row("Timeout (s)", _timeout, "Sim. nominal", _nominal);
            Row("Text column (0=auto)", _column, null, null);
            grid.Controls.Add(new Label { Text = "Text file", AutoSize = true, Margin = new Padding(0, 6, 4, 0) });
            var fileRow = new FlowLayoutPanel { AutoSize = true, Margin = new Padding(0) };
            fileRow.Controls.Add(_file);
            fileRow.Controls.Add(_browse);
            grid.Controls.Add(fileRow);
            grid.SetColumnSpan(fileRow, 3);
            grid.Controls.Add(_save);
            settings.Controls.Add(grid);

            var logBox = new GroupBox { Text = "Log", Dock = DockStyle.Fill };
            logBox.Controls.Add(_log);

            Controls.Add(logBox);
            Controls.Add(settings);
            Controls.Add(apply);
            Controls.Add(_value);
            Controls.Add(top);

            _source.Items.AddRange(Enum.GetNames(typeof(SourceKind)));
            _units.Items.AddRange(new object[] { LengthUnit.Millimeter.ToString(), LengthUnit.Inch.ToString() });
            _baud.Items.AddRange(new object[] { "1200", "2400", "4800", "9600", "19200", "38400", "57600", "115200" });
            try { _port.Items.AddRange(SerialPort.GetPortNames().OrderBy(p => p.Length).ThenBy(p => p).ToArray<object>()); }
            catch { /* no ports */ }

            _connect.Click += (s, e) => _plugin.SetConnected(!_plugin.Hub.IsConnected);
            _request.Click += (s, e) => { if (_plugin.Hub.IsConnected) _plugin.Hub.Source.RequestValue(); };
            _cancel.Click += (s, e) => CancelRequested = true;
            _applyLast.Click += (s, e) => ApplyLast();
            _autoApply.CheckedChanged += (s, e) => { _plugin.Settings.AutoApplyToSelection = _autoApply.Checked; SaveQuietly(); };
            _gaugeMode.CheckedChanged += (s, e) => { _plugin.Settings.FillGaugeDialog = _gaugeMode.Checked; SaveQuietly(); };
            _startGauge.Click += (s, e) => _plugin.StartGauge();
            _dumpGauge.Click += (s, e) => _plugin.LogGaugeDialog();
            _lock.Click += (s, e) =>
            {
                string sn = _plugin.Hub.Last?.Serial;
                if (string.IsNullOrEmpty(sn)) { _plugin.Log.Write("No S/N yet: press DATA once so the text file carries the gauge serial number."); return; }
                _plugin.LockSelection(sn);
            };
            _unlock.Click += (s, e) => _plugin.LockSelection(string.Empty);
            _oneByOne.CheckedChanged += (s, e) => { _plugin.Settings.OneObjectPerValue = _oneByOne.Checked; SaveQuietly(); };
            _objects.TextChanged += (s, e) => _plugin.ManualObjects = Mscl.SplitNames(_objects.Text);
            _seqBack.Click += (s, e) => { _plugin.Sequence.Back(); RefreshSequence(); };
            _seqSkip.Click += (s, e) => { _plugin.Sequence.Next(); RefreshSequence(); };
            _seqRestart.Click += (s, e) =>
            {
                IList<string> t = _plugin.TargetObjects();
                if (t != null) _plugin.Sequence.Start(t);
                RefreshSequence();
            };
            _control.Leave += (s, e) => { _plugin.Settings.DefaultControl = _control.Text.Trim(); SaveQuietly(); };
            _save.Click += (s, e) => SaveAndReconnect();
            _browse.Click += (s, e) => BrowseFile();
            _keyboard.KeyDown += (s, e) =>
            {
                if (e.KeyCode != Keys.Enter && e.KeyCode != Keys.Tab) return;
                e.SuppressKeyPress = true;
                string text = _keyboard.Text;
                _keyboard.Clear();
                if (text.Trim().Length == 0) return;
                if (_plugin.Hub.Source is KeyboardGaugeSource kb && kb.IsOpen) kb.Push(text);
                else _plugin.Hub.PushLine(text);      // works with any source
            };
        }

        private void LoadSettingsIntoControls()
        {
            PluginSettings s = _plugin.Settings;
            _source.SelectedItem = s.Source.ToString();
            _port.Text = s.PortName;
            _baud.Text = s.BaudRate.ToString(CultureInfo.InvariantCulture);
            _requestString.Text = s.RequestString;
            _file.Text = s.TextFilePath;
            _column.Value = Math.Max(0, Math.Min(99, s.TextColumn));
            _units.SelectedItem = (s.DeviceUnits == LengthUnit.Inch ? LengthUnit.Inch : LengthUnit.Millimeter).ToString();
            _channel.Value = Math.Max(0, Math.Min(999, s.ChannelFilter));
            _timeout.Value = Math.Max(1, Math.Min(3600, s.TimeoutMs / 1000));
            _nominal.Text = s.SimulatedNominal.ToString("R", CultureInfo.InvariantCulture);
            _control.Text = s.DefaultControl;
            _autoApply.Checked = s.AutoApplyToSelection;
            _oneByOne.Checked = s.OneObjectPerValue;
            _gaugeMode.Checked = s.FillGaugeDialog;
            RefreshSequence();
        }

        private void SaveAndReconnect()
        {
            PluginSettings s = PluginSettings.Load(PluginSettings.DefaultPath);
            if (Enum.TryParse(_source.SelectedItem as string, out SourceKind sk)) s.Source = sk;
            s.PortName = _port.Text.Trim();
            if (int.TryParse(_baud.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out int b)) s.BaudRate = b;
            s.RequestString = _requestString.Text;
            s.TextFilePath = _file.Text.Trim();
            s.TextColumn = (int)_column.Value;
            if (Enum.TryParse(_units.SelectedItem as string, out LengthUnit u)) s.DeviceUnits = u;
            s.ChannelFilter = (int)_channel.Value;
            s.TimeoutMs = (int)_timeout.Value * 1000;
            if (double.TryParse(_nominal.Text.Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out double n)) s.SimulatedNominal = n;
            s.DefaultControl = _control.Text.Trim();
            s.AutoApplyToSelection = _autoApply.Checked;
            s.OneObjectPerValue = _oneByOne.Checked;
            s.FillGaugeDialog = _gaugeMode.Checked;
            s.AutoConnect = true;
            s.Save(PluginSettings.DefaultPath);
            _plugin.Log.Write("Settings saved to " + PluginSettings.DefaultPath);
            _plugin.ApplySettings(s, connect: true);
        }

        private void BrowseFile()
        {
            using (var dlg = new OpenFileDialog
            {
                Title = "MarCom text file (Transfer to: Text File)",
                Filter = "Text files (*.txt;*.csv)|*.txt;*.csv|All files (*.*)|*.*",
                CheckFileExists = false,
            })
            {
                try
                {
                    string dir = System.IO.Path.GetDirectoryName(_file.Text);
                    if (!string.IsNullOrEmpty(dir) && System.IO.Directory.Exists(dir)) dlg.InitialDirectory = dir;
                }
                catch (ArgumentException) { }
                if (dlg.ShowDialog(this) == DialogResult.OK)
                {
                    _file.Text = dlg.FileName;
                    _source.SelectedItem = SourceKind.TextFile.ToString();
                }
            }
        }

        public void FocusKeyboardInput()
        {
            if (IsDisposed) return;
            Activate();
            _keyboard.Focus();
        }

        private void SaveQuietly()
        {
            try { _plugin.Settings.Save(PluginSettings.DefaultPath); }
            catch (Exception ex) { _plugin.Log.Write("Could not save settings: " + ex.Message); }
        }

        private void ApplyLast()
        {
            GaugeReading r = _plugin.Hub.Last;
            if (r == null) { _plugin.Log.Write("No value received yet."); return; }
            var ctrl = Mscl.SplitNames(_control.Text);
            if (ctrl.Count == 0) { _plugin.Log.Write("Enter a control name first."); return; }
            _plugin.ApplyToControl(ctrl, _plugin.ToProjectUnits(r), null);
        }

        public void RefreshState()
        {
            if (IsDisposed) return;
            if (InvokeRequired) { BeginInvoke((Action)RefreshState); return; }
            bool on = _plugin.Hub.IsConnected;
            _connect.Text = on ? "Disconnect" : "Connect";
            _status.Text = (on ? "● Connected  " : "○ Not connected  ") + (_plugin.Hub.Source?.Description ?? string.Empty);
            _status.ForeColor = on ? Color.ForestGreen : Color.Firebrick;
        }

        public void RefreshSequence()
        {
            if (IsDisposed) return;
            if (InvokeRequired) { BeginInvoke((Action)RefreshSequence); return; }
            _seq.Text = _plugin.Sequence.Describe();
        }

        public void ShowSerialCheck(bool ok, string text)
        {
            if (IsDisposed) return;
            _serialCheck.Text = text;
            _serialCheck.ForeColor = ok ? Color.ForestGreen : Color.White;
            _serialCheck.BackColor = ok ? SystemColors.Control : Color.Firebrick;
            _serialCheck.Visible = true;
        }

        public void ShowReading(GaugeReading r)
        {
            if (IsDisposed) return;
            _serial.Text = "Gauge S/N: " + (string.IsNullOrEmpty(r.Serial) ? "—" : r.Serial);
            double v = _plugin.ToProjectUnits(r);
            _value.Text = v.ToString("0.000#", CultureInfo.InvariantCulture);
        }

        public void ShowWaiting(bool waiting)
        {
            if (IsDisposed) return;
            CancelRequested = false;
            _waiting.Visible = waiting;
            _cancel.Visible = waiting;
        }

        private void OnLogLine(object sender, string line)
        {
            if (IsDisposed) return;
            if (InvokeRequired) { BeginInvoke((Action)(() => OnLogLine(sender, line))); return; }
            _log.Items.Add(line);
            while (_log.Items.Count > 300) _log.Items.RemoveAt(0);
            _log.TopIndex = _log.Items.Count - 1;
        }
    }
}
