using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace MahrGauge.Plugin
{
    /// <summary>Appends to %APPDATA%\MahrGaugePlugin\plugin.log and keeps the last lines for the panel.</summary>
    public sealed class PluginLog
    {
        private readonly object _lock = new object();
        private readonly LinkedList<string> _recent = new LinkedList<string>();
        private readonly string _path;

        public PluginLog(string path) { _path = path; }

        public event EventHandler<string> LineAdded;

        public string Path => _path;

        public IList<string> Recent
        {
            get { lock (_lock) return new List<string>(_recent); }
        }

        public void Write(string message)
        {
            string line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + "  " + message;
            lock (_lock)
            {
                _recent.AddLast(line);
                while (_recent.Count > 300)
                    _recent.RemoveFirst();
                try
                {
                    Directory.CreateDirectory(System.IO.Path.GetDirectoryName(_path));
                    File.AppendAllText(_path, line + Environment.NewLine, Encoding.UTF8);
                }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
            LineAdded?.Invoke(this, line);
        }
    }
}
