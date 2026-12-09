using System;
using System.Globalization;

namespace MahrGauge.Core
{
    /// <summary>Length unit attached to a value by the gauge or by MarCom.</summary>
    public enum LengthUnit
    {
        Unknown = 0,
        Millimeter = 1,
        Inch = 2,
    }

    /// <summary>One value received from a Mahr gauge (through MarCom).</summary>
    public sealed class GaugeReading
    {
        public GaugeReading(double value, LengthUnit unit, int? channel, string raw, DateTime timestamp, long sequence)
        {
            Value = value;
            Unit = unit;
            Channel = channel;
            Raw = raw ?? string.Empty;
            Timestamp = timestamp;
            Sequence = sequence;
        }

        /// <summary>Value exactly as sent, in <see cref="Unit"/>.</summary>
        public double Value { get; }

        public LengthUnit Unit { get; }

        /// <summary>Channel / port number set in MarCom (Virtual Interface Box), if the line carries one.</summary>
        public int? Channel { get; }

        /// <summary>The raw text line, kept for the log.</summary>
        public string Raw { get; }

        public DateTime Timestamp { get; }

        /// <summary>Increases by one for every reading accepted by a <see cref="GaugeHub"/>.</summary>
        public long Sequence { get; }

        /// <summary>Instrument serial number written by MarCom next to the value (e.g. "5.76\t4294967295"), or null.</summary>
        public string Serial { get; private set; }

        public GaugeReading WithSerial(string serial)
        {
            var r = new GaugeReading(Value, Unit, Channel, Raw, Timestamp, Sequence) { Serial = serial };
            return r;
        }

        public GaugeReading WithSequence(long sequence) =>
            new GaugeReading(Value, Unit, Channel, Raw, Timestamp, sequence) { Serial = Serial };

        /// <summary>
        /// Value in millimeters. <paramref name="fallbackUnit"/> is used when the line has no unit.
        /// </summary>
        public double ToMillimeters(LengthUnit fallbackUnit)
        {
            LengthUnit u = Unit == LengthUnit.Unknown ? fallbackUnit : Unit;
            return u == LengthUnit.Inch ? Value * 25.4 : Value;
        }

        public override string ToString()
        {
            string ch = Channel.HasValue ? $"ch{Channel.Value} " : string.Empty;
            string unit = Unit == LengthUnit.Millimeter ? " mm" : Unit == LengthUnit.Inch ? " in" : string.Empty;
            string sn = string.IsNullOrEmpty(Serial) ? string.Empty : "  S/N " + Serial;
            return ch + Value.ToString("0.0#####", CultureInfo.InvariantCulture) + unit + sn;
        }
    }
}
