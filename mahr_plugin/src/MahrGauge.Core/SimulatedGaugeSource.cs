using System;
using System.Globalization;
using System.Threading;

namespace MahrGauge.Core
{
    /// <summary>
    /// Produces caliper-like lines without hardware, to try the plug-in and MSCL macros in PolyWorks.
    /// A value is produced on <see cref="RequestValue"/> and, if <see cref="AutoIntervalMs"/> &gt; 0, periodically.
    /// </summary>
    public sealed class SimulatedGaugeSource : IGaugeSource
    {
        private readonly object _lock = new object();
        private readonly Random _random;
        private Timer _timer;

        public SimulatedGaugeSource(double nominal = 6.97, double noise = 0.02, int autoIntervalMs = 0, int seed = 12345)
        {
            Nominal = nominal;
            Noise = noise;
            AutoIntervalMs = autoIntervalMs;
            _random = new Random(seed);
        }

        public double Nominal { get; set; }
        public double Noise { get; set; }
        public int AutoIntervalMs { get; }
        public int Channel { get; set; } = 1;

        public string Description => "Simulation (" + Nominal.ToString("0.###", CultureInfo.InvariantCulture) + " mm)";

        public bool IsOpen { get; private set; }

        public event EventHandler<string> LineReceived;
        public event EventHandler<string> Error { add { } remove { } }

        public void Open()
        {
            lock (_lock)
            {
                IsOpen = true;
                if (AutoIntervalMs > 0 && _timer == null)
                    _timer = new Timer(_ => RequestValue(), null, AutoIntervalMs, AutoIntervalMs);
            }
        }

        public void Close()
        {
            lock (_lock)
            {
                IsOpen = false;
                _timer?.Dispose();
                _timer = null;
            }
        }

        public void RequestValue()
        {
            string line;
            lock (_lock)
            {
                if (!IsOpen)
                    return;
                double v = Nominal + (_random.NextDouble() * 2 - 1) * Noise;
                // Same shape as a Virtual Interface Box line with a channel number.
                line = Channel.ToString("00", CultureInfo.InvariantCulture)
                     + (v < 0 ? "-" : "+")
                     + Math.Abs(v).ToString("0000.000", CultureInfo.InvariantCulture)
                     + " mm";
            }
            LineReceived?.Invoke(this, line);
        }

        public void Dispose() => Close();
    }
}
