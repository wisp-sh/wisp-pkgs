const std = @import("std");
const clap = @import("upstream/clap.zig");
var input: [1024 * 1024]u8 align(16) = undefined;
var input_used: usize = 0;
var reset_input = false;
var scratch: [2 * 1024 * 1024]u8 align(16) = undefined;
var result_area: [2]u32 = undefined;
export fn cabi_realloc(old: u32, old_len: u32, alignment: u32, size: u32) u32 {
    if (reset_input) { input_used = 0; reset_input = false; }
    if (size == 0) return 0;
    const a: usize = @max(alignment, 1);
    const start = (input_used + a - 1) & ~(a - 1);
    if (start + size > input.len) @trap();
    input_used = start + size;
    const ptr = input[start..][0..size];
    if (old != 0) {
        const previous: [*]const u8 = @ptrFromInt(old);
        @memcpy(ptr[0..@min(old_len, size)], previous[0..@min(old_len, size)]);
    }
    return @intFromPtr(ptr.ptr);
}
const params = clap.parseParamsComptime(
    \\-h, --help       Show help.
    \\-v, --verbose    Increase verbosity.
    \\-n, --count <i32> A signed count.
    \\--name <str>     A Unicode name.
    \\<str>...        Files.
);
fn process(allocator: std.mem.Allocator, args: []const []const u8) ![]const u8 {
    var it = clap.args.SliceIterator{ .args = args };
    var parsed = try clap.parseEx(clap.Help, &params, clap.parsers.default, &it, .{ .allocator = allocator });
    defer parsed.deinit();
    return try std.json.Stringify.valueAlloc(allocator, .{
        .help = parsed.args.help,
        .verbose = parsed.args.verbose,
        .count = parsed.args.count,
        .name = parsed.args.name,
        .positionals = parsed.positionals[0],
    }, .{});
}
export fn parse(ptr: u32, len: u32) u32 {
    var allocator = std.heap.FixedBufferAllocator.init(&scratch);
    const a = allocator.allocator();
    const records: [*]const [2]u32 = @ptrFromInt(ptr);
    var args: [256][]const u8 = undefined;
    var output: []const u8 = "{\"error\":\"TooManyArguments\"}";
    if (len <= args.len) {
        for (0..len) |i| {
            const bytes: [*]const u8 = @ptrFromInt(records[i][0]);
            args[i] = bytes[0..records[i][1]];
        }
        output = process(a, args[0..len]) catch |err| blk: {
            break :blk std.json.Stringify.valueAlloc(a, .{ .@"error" = @errorName(err) }, .{}) catch "{\"error\":\"OutOfMemory\"}";
        };
    }
    result_area = .{ @intFromPtr(output.ptr), @intCast(output.len) };
    reset_input = true;
    return @intFromPtr(&result_area);
}
