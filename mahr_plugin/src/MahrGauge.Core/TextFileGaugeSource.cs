using System;
using System.Collections.Generic;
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
        private DateTime _lastWrite;
        private Encoding _encoding = Encoding.Default;
        private byte[] _head = new byte[0];
        private string _stalePending = string.Empty;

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
                if (File.Exists(Path))
                {
                    var fi = new FileInfo(Path);
                    _position = fi.Length;
                    _lastWrite = fi.LastWriteTimeUtc;
                    _encoding = DetectEncoding(Path);
                    _head = ReadHead(Path);
                }
                else
                {
                    _position = 0;
                    _lastWrite = DateTime.MinValue;
                    _head = new byte[0];
                }
                _stalePending = string.Empty;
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

        /// <summary>
        /// Reads what changed since the last call. Appended lines are reported one by one. If MarCom rewrote
        /// the file instead of appending (shorter, same size with a newer time, or different first bytes),
        /// only its last line is reported. A last line without a line end is reported once it has stayed the
        /// same for one poll period. Public so tests can drive it without the timer.
        /// </summary>
        public void Poll()
        {
            var lines = new List<string>();
            lock (_lock)
            {
                if (!IsOpen)
                    return;
                try
                {
                    if (!File.Exists(Path))
                        return;
                    var fi = new FileInfo(Path);
                    DateTime write = fi.LastWriteTimeUtc;
                    long length = fi.Length;
                    byte[] head = ReadHead(Path);
                    bool rewritten = length < _position
                        || (length == _position && write != _lastWrite && length > 0)
                        || !SamePrefix(_head, head);
                    _lastWrite = write;
                    _head = head;

                    if (rewritten)
                    {
                        _position = 0;
                        _lines.Reset();
                        _stalePending = string.Empty;
                        _encoding = DetectEncoding(Path);
                    }

                    if (length == _position)
                    {
                        string pending = _lines.Pending;
                        if (pending.Trim().Length > 0 && pending == _stalePending)
                        {
                            lines.Add(pending);
                            _lines.Reset();
                            _stalePending = string.Empty;
                        }
                        else
                        {
                            _stalePending = pending;
                        }
                    }
                    else
                    {
                        string chunk;
                        using (var fs = new FileStream(Path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                        {
                            long from = _position == 0 ? PreambleLength(fs) : _position;
                            fs.Seek(from, SeekOrigin.Begin);
                            var buf = new byte[Math.Max(0, fs.Length - from)];
                            int read = fs.Read(buf, 0, buf.Length);
                            _position = from + read;
                            chunk = _encoding.GetString(buf, 0, read);
                        }
                        lines.AddRange(_lines.Push(chunk));
                        _stalePending = _lines.Pending;     // reported at the next poll if nothing more arrives
                        if (rewritten)
                        {
                            string pending = _lines.Pending;
                            if (pending.Trim().Length > 0)
                            {
                                lines.Add(pending);
                                _lines.Reset();
                            }
                            if (lines.Count > 1)
                                lines.RemoveRange(0, lines.Count - 1);
                        }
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
            foreach (string line in lines)
                LineReceived?.Invoke(this, line);
        }

        private static byte[] ReadHead(string path)
        {
            try
            {
                using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    var b = new byte[(int)Math.Min(64, fs.Length)];
                    int n = fs.Read(b, 0, b.Length);
                    if (n < b.Length) Array.Resize(ref b, n);
                    return b;
                }
            }
            catch (IOException) { return new byte[0]; }
            catch (UnauthorizedAccessException) { return new byte[0]; }
        }

        private static bool SamePrefix(byte[] a, byte[] b)
        {
            int n = Math.Min(a.Length, b.Length);
            for (int i = 0; i < n; i++)
                if (a[i] != b[i]) return false;
            return true;
        }

        private static Encoding DetectEncoding(string path)
        {
            try
            {
                using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    var b = new byte[3];
                    int n = fs.Read(b, 0, 3);
                    if (n >= 2 && b[0] == 0xFF && b[1] == 0xFE) return Encoding.Unicode;
                    if (n >= 2 && b[0] == 0xFE && b[1] == 0xFF) return Encoding.BigEndianUnicode;
                    if (n >= 3 && b[0] == 0xEF && b[1] == 0xBB && b[2] == 0xBF) return Encoding.UTF8;
                }
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            return Encoding.Default;
        }

        private static long PreambleLength(FileStream fs)
        {
            var b = new byte[3];
            fs.Seek(0, SeekOrigin.Begin);
            int n = fs.Read(b, 0, 3);
            if (n >= 2 && ((b[0] == 0xFF && b[1] == 0xFE) || (b[0] == 0xFE && b[1] == 0xFF))) return 2;
            if (n >= 3 && b[0] == 0xEF && b[1] == 0xBB && b[2] == 0xBF) return 3;
            return 0;
        }

        public void Dispose() => Close();
    }
}
