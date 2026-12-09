// COM interface declarations for the PolyWorks SDK, written by hand from the IDL sources in
// PolyWorksSDKReferenceGuideCOM.chm (msl/ in this repository). IIDs and method order MUST match the IDL:
// a COM vtable is positional, so never reorder methods here.
//
//   IIMPlugin               f0cfafb2-0fad-11d8-93da-00b0d0224d3a   IIMPlugin.idl
//   IIMHost                 f0cfafb3-0fad-11d8-93da-00b0d0224d3a   IIMHost.idl
//   IIMCommand              f0cfafb4-0fad-11d8-93da-00b0d0224d3a   IIMCommand.idl
//   IIMCommand2             0BFB6DE9-1BEC-49c8-A3FE-C153423FF355   IIMCommand.idl
//   IIMCommandEnum          f0cfafb5-0fad-11d8-93da-00b0d0224d3a   IIMCommand.idl
//   IIMCommandArgument      f0cfafb6-0fad-11d8-93da-00b0d0224d3a   IIMCommandArgument.idl
//   IIMCommandArgumentEnum  f0cfafb7-0fad-11d8-93da-00b0d0224d3a   IIMCommandArgument.idl
//   IIMCommandParameter     4962BF3D-E83F-4d1d-BF58-FF75DE33EBCF   IIMCommandParameter.idl
//   IIMCommandParameterEnum 75DE1FD0-BCE3-4bff-910F-E22034ED27D1   IIMCommandParameter.idl
//   IIMUnitsUser            2E4984B7-2359-4458-BB97-F7E20CCE2C3F   IIMUnitsUser.idl
//   IIMMessageCenter        395CB4F7-4ADF-41f6-9CC1-C0ABE2B6054A   IIMMessageCenter.idl
//   IIMInspect              10976620-fc02-11d6-9394-00b0d0224d3a   IIMInspect.idl
//   IIMInspectProject       2d90e82a-1460-11d7-9397-00b0d0224d3a   IIMInspectProject.idl
//   IIMCommandCenter        214c846e-fbfd-11d6-9394-00b0d0224d3a   IIMCommandCenter.idl
//
// Interfaces the plug-in implements are NOT [ComImport]: TlbExp skips ComImport interfaces, and PolyWorks
// finds the plug-in by the coclass in the embedded type library implementing IIMPlugin (CI checks this).
// Interfaces PolyWorks implements stay [ComImport].
//
// Every method is [PreserveSig] so the HRESULT (S_OK = 0, S_FALSE = 1) is handled explicitly.

using System;
using System.Runtime.InteropServices;

namespace MahrGauge.Plugin.Interop
{
    internal static class HResult
    {
        public const int S_OK = 0;
        public const int S_FALSE = 1;
        public const int E_NOTIMPL = unchecked((int)0x80004001);
    }

    /// <summary>IMTypes.idl: ECommandReturnCodes</summary>
    [ComVisible(true)]
    public enum ECommandReturnCodes
    {
        E_CMD_SUCCEEDED = 0,
        E_CMD_FAILED = 1,
        E_CMD_CANCELLED = 2,
        E_CMD_ARG_INVALID_INDEX = 3,
        E_CMD_ARG_INVALID_STRING = 4,
        E_CMD_ARG_OUT_OF_RANGE = 5,
        E_CMD_CONSTRAINTS_NOT_RESPECTED = 6,
    }

    /// <summary>IMTypes.idl: EParameterDirection</summary>
    [ComVisible(true)]
    public enum EParameterDirection
    {
        E_PARAM_DIR_IN = 0x0001,
        E_PARAM_DIR_OUT = 0x0002,
    }

    /// <summary>IMTypes.idl: EParameterType</summary>
    [ComVisible(true)]
    public enum EParameterType
    {
        E_PARAM_TYPE_INTEGER = 0x0001,
        E_PARAM_TYPE_DOUBLE = 0x0002,
        E_PARAM_TYPE_STRING = 0x0003,
        E_PARAM_TYPE_INTEGER_ARRAY = 0x0004,
        E_PARAM_TYPE_DOUBLE_ARRAY = 0x0005,
        E_PARAM_TYPE_STRING_ARRAY = 0x0006,
        E_PARAM_TYPE_ANY_ARRAY = 0x0007,
    }

    /// <summary>IMTypes.idl: EArgumentValueType</summary>
    [ComVisible(true)]
    public enum EArgumentValueType
    {
        E_ARG_VALUE_TYPE_INTEGER = 0x0001,
        E_ARG_VALUE_TYPE_DOUBLE = 0x0002,
        E_ARG_VALUE_TYPE_STRING = 0x0003,
    }

    /// <summary>IMTypes.idl: EMessageTypes</summary>
    [ComVisible(true)]
    public enum EMessageTypes
    {
        E_MESSAGE_TYPE_CONFIRMATION = 0,
        E_MESSAGE_TYPE_ERROR = 1,
        E_MESSAGE_TYPE_INFORMATION = 2,
        E_MESSAGE_TYPE_QUESTION = 3,
        E_MESSAGE_TYPE_QUESTION_YNC = 4,
        E_MESSAGE_TYPE_QUESTION_WARNING = 5,
        E_MESSAGE_TYPE_WARNING = 6,
    }

    // ------------------------------------------------------------------ implemented by the plug-in

    [ComVisible(true), Guid("f0cfafb2-0fad-11d8-93da-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMPlugin
    {
        [PreserveSig] int PlgNameGet([MarshalAs(UnmanagedType.BStr)] out string name);
        [PreserveSig] int PlgVersionGet(ref int major, ref int minor, ref int dot);
        [PreserveSig] int Load([MarshalAs(UnmanagedType.Interface)] IIMHost host, out int returnVal);
        [PreserveSig] int Unload(out int returnVal);
    }

    [ComVisible(true), Guid("f0cfafb4-0fad-11d8-93da-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommand
    {
        [PreserveSig] int CmdNameGet([MarshalAs(UnmanagedType.BStr)] out string name);
        [PreserveSig] int CmdDescGet([MarshalAs(UnmanagedType.BStr)] out string desc);
        [PreserveSig] int Execute(out int returnVal);
        [PreserveSig] int MenuLocationGet([MarshalAs(UnmanagedType.BStr)] out string menuPath);
        [PreserveSig] int MenuDescGet([MarshalAs(UnmanagedType.BStr)] out string menuDesc);
    }

    [ComVisible(true), Guid("0BFB6DE9-1BEC-49c8-A3FE-C153423FF355"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommand2 : IIMCommand
    {
        // IIMCommand methods are repeated: C# COM interop does not inherit vtable slots.
        [PreserveSig] new int CmdNameGet([MarshalAs(UnmanagedType.BStr)] out string name);
        [PreserveSig] new int CmdDescGet([MarshalAs(UnmanagedType.BStr)] out string desc);
        [PreserveSig] new int Execute(out int returnVal);
        [PreserveSig] new int MenuLocationGet([MarshalAs(UnmanagedType.BStr)] out string menuPath);
        [PreserveSig] new int MenuDescGet([MarshalAs(UnmanagedType.BStr)] out string menuDesc);

        [PreserveSig] int ArgsTest([MarshalAs(UnmanagedType.Interface)] IIMCommandArgumentEnum args, out ECommandReturnCodes returnCode);
        [PreserveSig] int CmdDeprecatedNamesGet(IntPtr names);   // [in, out] SAFEARRAY(BSTR)*: left untouched (no deprecated names)
        [PreserveSig] int CmdIsObsolete([MarshalAs(UnmanagedType.VariantBool)] out bool isObsolete, [MarshalAs(UnmanagedType.BStr)] out string supersedingCmd);
        [PreserveSig] int CmdNoteGet([MarshalAs(UnmanagedType.BStr)] out string note);
        [PreserveSig] int Execute2([MarshalAs(UnmanagedType.Interface)] IIMCommandArgumentEnum args, out ECommandReturnCodes returnCode);
        [PreserveSig] int ParamsGet([MarshalAs(UnmanagedType.Interface)] out IIMCommandParameterEnum parameters);
    }

    [ComVisible(true), Guid("f0cfafb5-0fad-11d8-93da-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommandEnum
    {
        [PreserveSig] int CmdsGetNb(out int count);
        [PreserveSig] int CmdGet(int number, [MarshalAs(UnmanagedType.Interface)] out IIMCommand command);
    }

    [ComVisible(true), Guid("4962BF3D-E83F-4d1d-BF58-FF75DE33EBCF"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommandParameter
    {
        [PreserveSig] int ParamDescGet([MarshalAs(UnmanagedType.BStr)] out string desc);
        [PreserveSig] int ParamPossibleValuesGet([MarshalAs(UnmanagedType.BStr)] out string possibleValues);
        [PreserveSig] int ParamDirGet(out EParameterDirection dir);
        [PreserveSig] int ParamTypeGet(out EParameterType type);
        [PreserveSig] int ParamDefaultDoubleValueGet(out double defaultValue, out int returnVal);
        [PreserveSig] int ParamDefaultIntValueGet(out int defaultValue, out int returnVal);
        [PreserveSig] int ParamDefaultStringValueGet([MarshalAs(UnmanagedType.BStr)] out string defaultValue, out int returnVal);
    }

    [ComVisible(true), Guid("75DE1FD0-BCE3-4bff-910F-E22034ED27D1"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommandParameterEnum
    {
        [PreserveSig] int ParamsGetNb(out int count);
        [PreserveSig] int ParamGet(int number, [MarshalAs(UnmanagedType.Interface)] out IIMCommandParameter parameter);
    }

    [ComVisible(true), Guid("2E4984B7-2359-4458-BB97-F7E20CCE2C3F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMUnitsUser
    {
        [PreserveSig] int UnitsScalingFactorSet(double scalingFactor);
    }

    // ------------------------------------------------------------------ provided by PolyWorks

    [ComImport, ComVisible(true), Guid("f0cfafb3-0fad-11d8-93da-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMHost
    {
        [PreserveSig] int HostNameGet([MarshalAs(UnmanagedType.BStr)] out string name);
        [PreserveSig] int HostVersionGet(ref int major, ref int minor, ref int dot);
        [PreserveSig] int SharedMatrixRepositoryGet(ref IntPtr repository);   // deprecated, never used
        [PreserveSig] int WindowStyleSet(ref int windowHandle);
    }

    [ComImport, ComVisible(true), Guid("f0cfafb6-0fad-11d8-93da-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommandArgument
    {
        [PreserveSig] int ArgValuesGetNb(out int count);
        [PreserveSig] int ArgValueGetType(int index, out EArgumentValueType type);
        [PreserveSig] int ArgValueGetAsDouble(int index, out double value, out int returnVal);
        [PreserveSig] int ArgValueSetFromDouble(int index, double value, out int returnVal);
        [PreserveSig] int ArgValueGetAsInt(int index, out int value, out int returnVal);
        [PreserveSig] int ArgValueSetFromInt(int index, int value, out int returnVal);
        [PreserveSig] int ArgValueGetAsString(int index, [MarshalAs(UnmanagedType.BStr)] out string value, out int returnVal);
        [PreserveSig] int ArgValueSetFromString(int index, [MarshalAs(UnmanagedType.LPWStr)] string value, out int returnVal);
    }

    [ComImport, ComVisible(true), Guid("f0cfafb7-0fad-11d8-93da-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommandArgumentEnum
    {
        [PreserveSig] int ArgsGetNb(out int count);
        [PreserveSig] int ArgGet(int number, [MarshalAs(UnmanagedType.Interface)] out IIMCommandArgument argument);
    }

    [ComImport, ComVisible(true), Guid("395CB4F7-4ADF-41f6-9CC1-C0ABE2B6054A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMMessageCenter
    {
        [PreserveSig]
        int MessageBox(
            EMessageTypes type,
            [MarshalAs(UnmanagedType.BStr)] string message,
            [MarshalAs(UnmanagedType.BStr)] string details,
            [MarshalAs(UnmanagedType.BStr)] string title,
            int parentWindowHandle,
            [MarshalAs(UnmanagedType.VariantBool)] bool blocking,
            IntPtr messageQuery,
            int defaultButtonId,
            out int selectedButtonId);
    }

    [ComImport, ComVisible(true), Guid("214c846e-fbfd-11d6-9394-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMCommandCenter
    {
        [PreserveSig] int CommandExecute([MarshalAs(UnmanagedType.LPWStr)] string command, out int returnVal);
        [PreserveSig] int ReturnValueGetAsString(int retCode, [MarshalAs(UnmanagedType.BStr)] out string text);
        [PreserveSig] int ReturnValueIsSuccess(int retCode, out int isSuccess);
        [PreserveSig] int ScriptExecuteFromBuffer([MarshalAs(UnmanagedType.LPWStr)] string script, [MarshalAs(UnmanagedType.LPWStr)] string arguments, out int returnVal);
        [PreserveSig] int ScriptExecuteFromFile([MarshalAs(UnmanagedType.LPWStr)] string fileName, [MarshalAs(UnmanagedType.LPWStr)] string arguments, out int returnVal);
        [PreserveSig] int ScriptVariableGetValueAsFloat([MarshalAs(UnmanagedType.LPWStr)] string varName, int index, out float value, out int returnVal);
        [PreserveSig] int ScriptVariableGetValueAsInt([MarshalAs(UnmanagedType.LPWStr)] string varName, int index, out int value, out int returnVal);
        [PreserveSig] int ScriptVariableGetValueAsString([MarshalAs(UnmanagedType.LPWStr)] string varName, int index, [MarshalAs(UnmanagedType.BStr)] out string value, out int returnVal);
        [PreserveSig] int ScriptVariableGetNbValues([MarshalAs(UnmanagedType.LPWStr)] string varName, out int count);
    }

    [ComImport, ComVisible(true), Guid("2d90e82a-1460-11d7-9397-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMInspectProject
    {
        [PreserveSig] int CommandCenterCreate([MarshalAs(UnmanagedType.Interface)] out IIMCommandCenter commandCenter);
        // PointCloudCreateData follows in the IDL; not used.
    }

    [ComImport, ComVisible(true), Guid("10976620-fc02-11d6-9394-00b0d0224d3a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IIMInspect
    {
        [PreserveSig] int Login([MarshalAs(UnmanagedType.LPWStr)] string userName);
        [PreserveSig] int ProjectGetCurrent([MarshalAs(UnmanagedType.Interface)] out IIMInspectProject project);
    }
}
