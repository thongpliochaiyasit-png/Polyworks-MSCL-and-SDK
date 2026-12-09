using System;
using System.IO.Ports;
using MahrGauge.Core;

namespace MahrGauge.Plugin
{
    /// <summary>
    /// Reads lines from a COM port: the virtual port pair that MarCom's "Virtual Interface Box"
    /// writes to (VSP Eltima), or a Mahr gauge on a serial data cable.
    /// </summary>
    public sealed class SerialGaugeSource : IGaugeSource
    {
        private readonly object _lock = new object();
        private readonly LineAssembler _lines = new LineAssembler();
        private readonly PluginSettings _settings;
        private SerialPort _port;

        public SerialGaugeSource(PluginSettings settings) { _settings = settings; }

        public string Description =>
            $"{_settings.PortName} {_settings.BaudRate} {_settings.DataBits}{ParityLetter()}{StopBitsText()}";

        public bool IsOpen
        {
            get { lock (_lock) return _port != null && _port.IsOpen; }
        }

        public event EventHandler<string> LineReceived;
        public event EventHandler<string> Error;

        public void Open()
        {
            lock (_lock)
            {
                if (_port != null && _port.IsOpen)
                    return;
                var p = new SerialPort(_settings.PortName, _settings.BaudRate,
                    ParseEnum(_settings.Parity, Parity.None), _settings.DataBits,
                    ParseEnum(_settings.StopBits, StopBits.One))
                {
                    Handshake = Handshake.None,
                    DtrEnable = true,
                    RtsEnable = true,
                    NewLine = "\r",
                    ReadTimeout = 500,
                    WriteTimeout = 500,
                };
                p.DataReceived += OnData;
                p.ErrorReceived += (s, e) => Error?.Invoke(this, "Serial error " + e.EventType);
                p.Open();          // throws if the port is missing or busy; the caller reports it
                _port = p;
                _lines.Reset();
            }
        }

        public void Close()
        {
            lock (_lock)
            {
                if (_port == null)
                    return;
                try
                {
                    _port.DataReceived -= OnData;
                    if (_port.IsOpen)
                        _port.Close();
                }
                catch (Exception ex)
                {
                    Error?.Invoke(this, ex.Message);
                }
                _port.Dispose();
                _port = null;
            }
        }

        public void RequestValue()
        {
            string req = PluginSettings.Unescape(_settings.RequestString);
            if (req.Length == 0)
                return;
            lock (_lock)
            {
                if (_port == null || !_port.IsOpen)
                    return;
                _port.Write(req);
            }
        }

        private void OnData(object sender, SerialDataReceivedEventArgs e)
        {
            string chunk;
            try
            {
                lock (_lock)
                {
                    if (_port == null || !_port.IsOpen)
                        return;
                    chunk = _port.ReadExisting();
                }
            }
            catch (Exception ex)
            {
                Error?.Invoke(this, ex.Message);
                return;
            }
            foreach (string line in _lines.Push(chunk))
                LineReceived?.Invoke(this, line);
        }

        private string ParityLetter()
        {
            switch (ParseEnum(_settings.Parity, Parity.None))
            {
                case Parity.Even: return "E";
                case Parity.Odd: return "O";
                case Parity.Mark: return "M";
                case Parity.Space: return "S";
                default: return "N";
            }
        }

        private string StopBitsText()
        {
            switch (ParseEnum(_settings.StopBits, StopBits.One))
            {
                case StopBits.Two: return "2";
                case StopBits.OnePointFive: return "1.5";
                default: return "1";
            }
        }

        private static T ParseEnum<T>(string text, T fallback) where T : struct =>
            Enum.TryParse(text, true, out T v) ? v : fallback;

        public void Dispose() => Close();
    }
}
