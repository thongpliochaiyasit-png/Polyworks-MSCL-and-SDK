using System;
using System.IO;
using System.Text;
using System.Threading;

namespace MahrGauge.Core
{
    /// <summary>
    /// Follows a text file that MarCom appends values to ("Transfer to: Text file").
    /// Only lines written after <see cref="Open"/> are reported.
    /// </summary>
    public sealed class TextFileGaugeSource : IGaugeSource
    {
        private readonly object _lock = new object();
        private readonly LineAssembler _lines = new LineAssembler();
        private readonly int _pollMs;
        private Timer _timer;
        private long _position;

        public TextFileGaugeSource(string path, int pollMs = 200)
        {
            Path = path ?? throw new ArgumentNullException(nameof(path));
            _pollMs = pollMs;
        }

        public string Path { get; }

        public string Description => "Text file " + Path;

        public bool IsOpen { get; private set; }

        public event EventHandler<string> LineReceived;
        public event EventHandler<string> Error;

        public void Open()
        {
            lock (_lock)
            {
                if (IsOpen)
                    return;
                _position = File.Exists(Path) ? new FileInfo(Path).Length : 0;
                _lines.Reset();
                IsOpen = true;
                _timer = new Timer(_ => Poll(), null, _pollMs, _pollMs);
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
            // MarCom decides when to write; nothing to trigger from here.
        }

        /// <summary>Reads what was appended since the last call. Public so tests can drive it without the timer.</summary>
        public void Poll()
        {
            string chunk = null;
            lock (_lock)
            {
                if (!IsOpen)
                    return;
                try
                {
                    if (!File.Exists(Path))
                        return;
                    using (var fs = new FileStream(Path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                    {
                        if (fs.Length < _position)      // file was emptied / recreated
                        {
                            _position = 0;
                            _lines.Reset();
                        }
                        if (fs.Length == _position)
                            return;
                        fs.Seek(_position, SeekOrigin.Begin);
                        var buf = new byte[fs.Length - _position];
                        int read = fs.Read(buf, 0, buf.Length);
                        _position += read;
                        chunk = Encoding.Default.GetString(buf, 0, read);
                    }
                }
                catch (IOException ex)
                {
                    Error?.Invoke(this, ex.Message);
                    return;
                }
                catch (UnauthorizedAccessException ex)
                {
                    Error?.Invoke(this, ex.Message);
                    return;
                }
            }
            foreach (string line in _lines.Push(chunk))
                LineReceived?.Invoke(this, line);
        }

        public void Dispose() => Close();
    }
}
