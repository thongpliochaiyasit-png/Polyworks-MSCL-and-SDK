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

        public GaugeReading WithSequence(long sequence) =>
            new GaugeReading(Value, Unit, Channel, Raw, Timestamp, sequence);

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
            return ch + Value.ToString("0.0#####", CultureInfo.InvariantCulture) + unit;
        }
    }
}
