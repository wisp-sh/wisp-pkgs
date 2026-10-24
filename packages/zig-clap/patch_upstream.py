"""Mechanical Zig 0.17 compatibility edits for the pinned zig-clap release."""
import difflib
from pathlib import Path


def apply(root, expected=None):
    root=Path(root); diff=''
    for relative in ['clap.zig','clap/codepoint_counting_writer.zig']:
        p=root/relative; original=p.read_text(); text=original
        if relative=='clap.zig':
            edits=[('("a" ** 300)', "@as([300]u8, @splat('a'))"),
                   ('.capacity = slice.len,','.capacity = slice.len,\n        .pointer_stability = .{},'),
                   ('std.builtin.Type.StructField.Attributes','std.lang.Type.Struct.FieldAttributes')]
            for old,new in edits:
                if text.count(old)!=1:raise ValueError('patch context changed: '+old)
                text=text.replace(old,new)
            old='inline for (std.meta.fields(@TypeOf(arguments))) |field| {'
            begin=text.index(old);end=text.index('\n    // We are done parsing, but our positionals',begin)
            part=text[begin:end].replace(old,'inline for (comptime std.meta.fieldNames(@TypeOf(arguments))) |field_name| {').replace('field.type','@TypeOf(@field(arguments, field_name))').replace('field.name','field_name')
            text=text[:begin]+part+text[end:]
            old='inline for (@typeInfo(@TypeOf(arguments.*)).@"struct".fields) |field| {'
            begin=text.index(old);end=text.index('\nconst MultiArgKind',begin)
            part=text[begin:end].replace(old,'inline for (comptime std.meta.fieldNames(@TypeOf(arguments.*))) |field_name| {').replace('field.type','@TypeOf(@field(arguments.*, field_name))').replace('field.name','field_name')
            text=text[:begin]+part+text[end:]
        else:
            text=text.replace('"blåhaj" ** 100','@as([700]u8, @bitCast(@as([100][7]u8, @splat("blåhaj".*))))')
        diff+=''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile='a/'+relative,tofile='b/'+relative))
        p.write_text(text)
    if expected is not None and diff!=Path(expected).read_text():raise ValueError('retained upstream patch differs from applied edits')
    return diff
