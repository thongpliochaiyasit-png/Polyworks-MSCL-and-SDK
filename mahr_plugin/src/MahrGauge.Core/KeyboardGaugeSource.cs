using System;

namespace MahrGauge.Core
{
    /// <summary>
    /// Values typed by MarCom's "Keyboard code" target (or by hand) into the plug-in panel's input box.
    /// Needs no driver and no port: the panel calls <see cref="Push"/> when Enter is received.
    /// </summary>
    public sealed class KeyboardGaugeSource : IGaugeSource
    {
        public string Description => "Keyboard input (MarCom keyboard code into the panel)";

        public bool IsOpen { get; private set; }

        public event EventHandler<string> LineReceived;
        public event EventHandler<string> Error { add { } remove { } }

        public void Open() => IsOpen = true;

        public void Close() => IsOpen = false;

        /// <summary>MarCom sends the value when its request key (e.g. F2) or the gauge's DATA key is pressed.</summary>
        public void RequestValue() { }

        public void Push(string text)
        {
            if (IsOpen && !string.IsNullOrWhiteSpace(text))
                LineReceived?.Invoke(this, text.Trim());
        }

        public void Dispose() => Close();
    }
}
