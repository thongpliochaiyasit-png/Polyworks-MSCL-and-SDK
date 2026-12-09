using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace MahrGauge.Core
{
    public enum SourceKind
    {
        /// <summary>MarCom "Virtual Interface Box" on a virtual COM port pair (VSP Eltima), or a gauge on a serial cable.</summary>
        Serial,
        /// <summary>MarCom "Text file" target.</summary>
        TextFile,
        /// <summary>No hardware: values are generated.</summary>
        Simulated,
        /// <summary>MarCom "Keyboard code" target typing into the plug-in panel's input box. No driver needed.</summary>
        Keyboard,
    }

    /// <summary>
    /// Plug-in settings, stored as plain "key = value" lines in
    /// %APPDATA%\MahrGaugePlugin\settings.ini so they can be edited by hand.
    /// </summary>
    public sealed class PluginSettings
    {
        public SourceKind Source { get; set; } = SourceKind.TextFile;

        public string PortName { get; set; } = "COM11";
        public int BaudRate { get; set; } = 9600;
        public int DataBits { get; set; } = 8;
        /// <summary>None, Odd, Even, Mark, Space.</summary>
        public string Parity { get; set; } = "None";
        /// <summary>One, OnePointFive, Two.</summary>
        public string StopBits { get; set; } = "One";
        /// <summary>Text sent to ask for a value (escape sequences \r \n allowed). Empty = only listen.</summary>
        public string RequestString { get; set; } = string.Empty;

        public string TextFilePath { get; set; } = DefaultMarComTextFile;

        /// <summary>Where MarCom Professional proposes its text file for the first device.</summary>
        public static string DefaultMarComTextFile =>
            System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "MarComProf", "dat", "Device1.txt");

        /// <summary>Field of a delimited line holding the value (1 = first); 0 = automatic.</summary>
        public int TextColumn { get; set; }

        public double SimulatedNominal { get; set; } = 6.97;

        /// <summary>Unit used when the line has none.</summary>
        public LengthUnit DeviceUnits { get; set; } = LengthUnit.Millimeter;

        /// <summary>0 = accept every channel.</summary>
        public int ChannelFilter { get; set; }

        public int TimeoutMs { get; set; } = 60000;

        /// <summary>Control(s) to fill when no name is given (panel and MAHR MEASURE CONTROL with an empty name).</summary>
        public string DefaultControl { get; set; } = string.Empty;

        /// <summary>Connect the gauge when the plug-in is loaded.</summary>
        public bool AutoConnect { get; set; } = true;

        /// <summary>Panel: write each received value to the selected objects at once.</summary>
        public bool AutoApplyToSelection { get; set; }

        /// <summary>With AutoApplyToSelection: each value goes to the next selected object instead of all of them.</summary>
        public bool OneObjectPerValue { get; set; } = true;

        /// <summary>Each value fills PolyWorks' Gauge dialog (Create Measured Component) and presses Create.</summary>
        public bool FillGaugeDialog { get; set; } = true;

        /// <summary>Custom property of measurement objects holding the serial number of the only gauge allowed to measure them.</summary>
        public string SerialProperty { get; set; } = "Gauge S/N";

        public static string DefaultPath =>
            System.IO.Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                "MahrGaugePlugin", "settings.ini");

        public static string Unescape(string s) =>
            (s ?? string.Empty).Replace("\\r", "\r").Replace("\\n", "\n").Replace("\\t", "\t");

        public static PluginSettings Load(string path)
        {
            var s = new PluginSettings();
            if (!File.Exists(path))
                return s;
            foreach (string raw in File.ReadAllLines(path, Encoding.UTF8))
            {
                string line = raw.Trim().TrimStart('﻿');
                if (line.Length == 0 || line.StartsWith("#") || line.StartsWith(";"))
                    continue;
                int eq = line.IndexOf('=');
                if (eq <= 0)
                    continue;
                s.Set(line.Substring(0, eq).Trim(), line.Substring(eq + 1).Trim());
            }
            return s;
        }

        public void Save(string path)
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(path));
            var sb = new StringBuilder();
            sb.AppendLine("# Mahr MarCom Gauge plug-in for PolyWorks|Inspector");
            foreach (KeyValuePair<string, string> kv in Items())
                sb.Append(kv.Key).Append(" = ").AppendLine(kv.Value);
            File.WriteAllText(path, sb.ToString(), new UTF8Encoding(false));
        }

        public IEnumerable<KeyValuePair<string, string>> Items()
        {
            var ci = CultureInfo.InvariantCulture;
            yield return Kv("Source", Source.ToString());
            yield return Kv("PortName", PortName);
            yield return Kv("BaudRate", BaudRate.ToString(ci));
            yield return Kv("DataBits", DataBits.ToString(ci));
            yield return Kv("Parity", Parity);
            yield return Kv("StopBits", StopBits);
            yield return Kv("RequestString", RequestString);
            yield return Kv("TextFilePath", TextFilePath);
            yield return Kv("TextColumn", TextColumn.ToString(ci));
            yield return Kv("SimulatedNominal", SimulatedNominal.ToString("R", ci));
            yield return Kv("DeviceUnits", DeviceUnits.ToString());
            yield return Kv("ChannelFilter", ChannelFilter.ToString(ci));
            yield return Kv("TimeoutMs", TimeoutMs.ToString(ci));
            yield return Kv("DefaultControl", DefaultControl);
            yield return Kv("AutoConnect", AutoConnect ? "true" : "false");
            yield return Kv("AutoApplyToSelection", AutoApplyToSelection ? "true" : "false");
            yield return Kv("OneObjectPerValue", OneObjectPerValue ? "true" : "false");
            yield return Kv("FillGaugeDialog", FillGaugeDialog ? "true" : "false");
            yield return Kv("SerialProperty", SerialProperty);
        }

        private static KeyValuePair<string, string> Kv(string k, string v) => new KeyValuePair<string, string>(k, v ?? string.Empty);

        private void Set(string key, string value)
        {
            var ci = CultureInfo.InvariantCulture;
            switch (key.ToLowerInvariant())
            {
                case "source":
                    if (Enum.TryParse(value, true, out SourceKind sk)) Source = sk;
                    break;
                case "portname": PortName = value; break;
                case "baudrate": if (int.TryParse(value, NumberStyles.Integer, ci, out int b)) BaudRate = b; break;
                case "databits": if (int.TryParse(value, NumberStyles.Integer, ci, out int d)) DataBits = d; break;
                case "parity": Parity = value; break;
                case "stopbits": StopBits = value; break;
                case "requeststring": RequestString = value; break;
                case "textfilepath": if (value.Length > 0) TextFilePath = value; break;
                case "textcolumn": if (int.TryParse(value, NumberStyles.Integer, ci, out int col) && col >= 0) TextColumn = col; break;
                case "simulatednominal":
                    if (double.TryParse(value, NumberStyles.Float, ci, out double n)) SimulatedNominal = n;
                    break;
                case "deviceunits":
                    if (Enum.TryParse(value, true, out LengthUnit u)) DeviceUnits = u;
                    break;
                case "channelfilter": if (int.TryParse(value, NumberStyles.Integer, ci, out int c)) ChannelFilter = c; break;
                case "timeoutms": if (int.TryParse(value, NumberStyles.Integer, ci, out int t) && t > 0) TimeoutMs = t; break;
                case "defaultcontrol": DefaultControl = value; break;
                case "autoconnect": AutoConnect = ParseBool(value, AutoConnect); break;
                case "autoapplytoselection": AutoApplyToSelection = ParseBool(value, AutoApplyToSelection); break;
                case "oneobjectpervalue": OneObjectPerValue = ParseBool(value, OneObjectPerValue); break;
                case "fillgaugedialog": FillGaugeDialog = ParseBool(value, FillGaugeDialog); break;
                case "serialproperty": if (value.Trim().Length > 0) SerialProperty = value.Trim(); break;
            }
        }

        private static bool ParseBool(string v, bool fallback)
        {
            switch ((v ?? string.Empty).Trim().ToLowerInvariant())
            {
                case "1": case "true": case "yes": case "on": return true;
                case "0": case "false": case "no": case "off": return false;
                default: return fallback;
            }
        }
    }
}
