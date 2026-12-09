using System;
using System.Collections.Generic;
using System.Text;

namespace MahrGauge.Core
{
    /// <summary>
    /// Turns a stream of characters (serial port, file tail) into complete lines.
    /// CR, LF and CR+LF all end a line; empty lines are dropped.
    /// </summary>
    public sealed class LineAssembler
    {
        private readonly StringBuilder _buffer = new StringBuilder();
        private readonly int _maxLength;
        private bool _discarding;

        public LineAssembler(int maxLength = 256)
        {
            _maxLength = maxLength;
        }

        public IList<string> Push(string chunk)
        {
            var lines = new List<string>();
            if (string.IsNullOrEmpty(chunk))
                return lines;
            foreach (char c in chunk)
            {
                if (c == '\r' || c == '\n')
                {
                    if (_buffer.Length > 0 && !_discarding)
                        lines.Add(_buffer.ToString());
                    _buffer.Clear();
                    _discarding = false;
                }
                else if (!_discarding)
                {
                    _buffer.Append(c);
                    if (_buffer.Length > _maxLength)   // garbage without line ends: drop up to the next line end
                    {
                        _buffer.Clear();
                        _discarding = true;
                    }
                }
            }
            return lines;
        }

        /// <summary>Text received after the last line end (not a complete line yet).</summary>
        public string Pending => _buffer.ToString();

        public void Reset()
        {
            _buffer.Clear();
            _discarding = false;
        }
    }
}
