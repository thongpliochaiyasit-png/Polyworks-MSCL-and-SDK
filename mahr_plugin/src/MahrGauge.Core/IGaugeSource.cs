using System;

namespace MahrGauge.Core
{
    /// <summary>Where gauge lines come from: MarCom virtual COM port, MarCom text file, or simulation.</summary>
    public interface IGaugeSource : IDisposable
    {
        /// <summary>Short text for the panel and the log, e.g. "COM7 9600 8N1".</summary>
        string Description { get; }

        bool IsOpen { get; }

        void Open();

        void Close();

        /// <summary>
        /// Asks the source for a value (sends the configured request string on a serial port,
        /// generates a value in simulation). Does nothing when the source cannot be triggered.
        /// </summary>
        void RequestValue();

        /// <summary>Raised (on any thread) for every complete text line received.</summary>
        event EventHandler<string> LineReceived;

        /// <summary>Raised (on any thread) when the source fails, e.g. the COM port disappears.</summary>
        event EventHandler<string> Error;
    }
}
