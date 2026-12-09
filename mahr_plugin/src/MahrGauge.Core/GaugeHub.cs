using System;
using System.Threading;

namespace MahrGauge.Core
{
    /// <summary>
    /// Owns the current <see cref="IGaugeSource"/>, parses its lines, keeps the last reading
    /// and lets a caller wait for the next one (MAHR MEASURE).
    /// </summary>
    public sealed class GaugeHub : IDisposable
    {
        private readonly object _lock = new object();
        private readonly Func<DateTime> _clock;
        private IGaugeSource _source;
        private GaugeReading _last;
        private long _sequence;

        public GaugeHub(Func<DateTime> clock = null)
        {
            _clock = clock ?? (() => DateTime.Now);
        }

        /// <summary>Only accept lines carrying this channel number (lines without a channel are always accepted).</summary>
        public int? ChannelFilter { get; set; }

        /// <summary>Field to read in delimited lines (1 = first); 0 = automatic. See <see cref="MarComLineParser.Parse(string, DateTime, int)"/>.</summary>
        public int FieldColumn { get; set; }

        public IGaugeSource Source
        {
            get { lock (_lock) return _source; }
        }

        public bool IsConnected
        {
            get { lock (_lock) return _source != null && _source.IsOpen; }
        }

        public GaugeReading Last
        {
            get { lock (_lock) return _last; }
        }

        /// <summary>Sequence number of the last accepted reading (0 = none yet).</summary>
        public long Sequence
        {
            get { lock (_lock) return _sequence; }
        }

        /// <summary>Raised (on the source's thread) for each accepted reading.</summary>
        public event EventHandler<GaugeReading> ReadingReceived;

        /// <summary>Raised for lines that were ignored and for source errors (for the panel's log).</summary>
        public event EventHandler<string> Log;

        public void SetSource(IGaugeSource source)
        {
            IGaugeSource old;
            lock (_lock)
            {
                old = _source;
                _source = source;
            }
            if (old != null)
            {
                old.LineReceived -= OnSourceLine;
                old.Error -= OnSourceError;
                old.Dispose();
            }
            if (source != null)
            {
                source.LineReceived += OnSourceLine;
                source.Error += OnSourceError;
            }
        }

        public void Connect()
        {
            IGaugeSource s = Source ?? throw new InvalidOperationException("No gauge source configured.");
            s.Open();
            Log?.Invoke(this, "Connected: " + s.Description);
        }

        public void Disconnect()
        {
            IGaugeSource s = Source;
            if (s == null)
                return;
            s.Close();
            Log?.Invoke(this, "Disconnected: " + s.Description);
        }

        /// <summary>Feeds one line as if the source had sent it. Returns the accepted reading or null.</summary>
        public GaugeReading PushLine(string line)
        {
            GaugeReading r = MarComLineParser.Parse(line, _clock(), FieldColumn);
            if (r == null)
            {
                Log?.Invoke(this, "Ignored line: \"" + (line ?? string.Empty).Trim() + "\"");
                return null;
            }
            int? filter = ChannelFilter;
            if (filter.HasValue && r.Channel.HasValue && r.Channel.Value != filter.Value)
            {
                Log?.Invoke(this, "Ignored channel " + r.Channel.Value + ": \"" + r.Raw + "\"");
                return null;
            }
            lock (_lock)
            {
                _sequence++;
                r = r.WithSequence(_sequence);
                _last = r;
                Monitor.PulseAll(_lock);
            }
            ReadingReceived?.Invoke(this, r);
            return r;
        }

        /// <summary>
        /// Waits until a reading newer than <paramref name="afterSequence"/> arrives.
        /// <paramref name="pump"/> is called about every 20 ms so a UI thread can keep processing messages.
        /// Returns null on timeout or when <paramref name="isCancelled"/> returns true.
        /// </summary>
        public GaugeReading WaitForNext(long afterSequence, TimeSpan timeout, Action pump = null, Func<bool> isCancelled = null)
        {
            DateTime end = DateTime.UtcNow + timeout;
            while (true)
            {
                lock (_lock)
                {
                    if (_last != null && _last.Sequence > afterSequence)
                        return _last;
                    TimeSpan left = end - DateTime.UtcNow;
                    if (left <= TimeSpan.Zero)
                        return null;
                    Monitor.Wait(_lock, left < TimeSpan.FromMilliseconds(20) ? left : TimeSpan.FromMilliseconds(20));
                }
                pump?.Invoke();
                if (isCancelled != null && isCancelled())
                    return null;
            }
        }

        private void OnSourceLine(object sender, string line) => PushLine(line);

        private void OnSourceError(object sender, string message) => Log?.Invoke(this, "Error: " + message);

        public void Dispose() => SetSource(null);
    }
}
