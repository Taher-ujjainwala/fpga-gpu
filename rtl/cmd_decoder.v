`timescale 1ns / 1ps

// Command FIFO + sequencer.
//   8'h01 : filled rectangle     8'h02 : Bresenham line     8'h04 : page flip
// Commands are queued (16 deep) and executed strictly one at a time, so a
// command arriving while an engine is busy is no longer lost. A page flip
// waits until the swap has actually happened before the next command runs.
module cmd_decoder (
    input  wire        clk_gpu,
    input  wire        rst_n,

    // From UART receiver
    input  wire        cmd_start,
    input  wire [7:0]  cmd_op,
    input  wire [8:0]  cmd_x0,
    input  wire [7:0]  cmd_y0,
    input  wire [8:0]  cmd_x1_w,
    input  wire [7:0]  cmd_y1_h,
    input  wire [7:0]  cmd_color,
    output wire        cmd_busy,
    output reg         cmd_overflow,   // sticky: a command was dropped (FIFO full)

    // Parameters of the command currently being executed (to the engines)
    output reg  [8:0]  eng_x0,
    output reg  [7:0]  eng_y0,
    output reg  [8:0]  eng_x1_w,
    output reg  [7:0]  eng_y1_h,
    output reg  [7:0]  eng_color,

    // Rect engine
    output wire        rect_start,
    input  wire        rect_busy,
    input  wire        rect_we,
    input  wire [16:0] rect_addr,
    input  wire [7:0]  rect_din,

    // Line engine
    output wire        line_start,
    input  wire        line_busy,
    input  wire        line_we,
    input  wire [16:0] line_addr,
    input  wire [7:0]  line_din,

    // Port A mux
    output wire        fb_we_a,
    output wire [16:0] fb_addr_a,
    output wire [7:0]  fb_din_a,

    // Page flip
    output wire        flip_req,
    input  wire        flip_busy
);

    localparam OP_RECT = 8'h01,
               OP_LINE = 8'h02,
               OP_FLIP = 8'h04;

    // ---------------- 16-entry command FIFO ----------------
    reg [49:0] fifo_mem [0:15];
    reg [4:0]  wr_ptr, rd_ptr;

    wire fifo_empty = (wr_ptr == rd_ptr);
    wire fifo_full  = (wr_ptr[4] != rd_ptr[4]) && (wr_ptr[3:0] == rd_ptr[3:0]);
    wire [49:0] fifo_head = fifo_mem[rd_ptr[3:0]];

    always @(posedge clk_gpu) begin
        if (cmd_start && !fifo_full)
            fifo_mem[wr_ptr[3:0]] <= {cmd_op, cmd_x0, cmd_y0, cmd_x1_w, cmd_y1_h, cmd_color};
    end

    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            wr_ptr       <= 5'd0;
            cmd_overflow <= 1'b0;
        end else if (cmd_start) begin
            if (fifo_full) cmd_overflow <= 1'b1;
            else           wr_ptr <= wr_ptr + 1'b1;
        end
    end

    // ---------------- Sequencer ----------------
    localparam D_IDLE  = 2'd0,
               D_START = 2'd1,
               D_WAIT  = 2'd2;

    reg [1:0] dstate;
    reg [7:0] op_q;
    reg       active_sel;   // 0 = rect, 1 = line

    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            dstate     <= D_IDLE;
            rd_ptr     <= 5'd0;
            op_q       <= 8'd0;
            active_sel <= 1'b0;
            eng_x0     <= 9'd0;
            eng_y0     <= 8'd0;
            eng_x1_w   <= 9'd0;
            eng_y1_h   <= 8'd0;
            eng_color  <= 8'd0;
        end else begin
            case (dstate)
                D_IDLE: begin
                    if (!fifo_empty) begin
                        {op_q, eng_x0, eng_y0, eng_x1_w, eng_y1_h, eng_color} <= fifo_head;
                        rd_ptr <= rd_ptr + 1'b1;
                        dstate <= D_START;
                    end
                end

                // One-cycle start pulse; the mux select changes only for draw ops
                D_START: begin
                    if (op_q == OP_LINE)      active_sel <= 1'b1;
                    else if (op_q == OP_RECT) active_sel <= 1'b0;

                    if (op_q == OP_RECT || op_q == OP_LINE || op_q == OP_FLIP)
                        dstate <= D_WAIT;
                    else
                        dstate <= D_IDLE;       // unknown opcode: ignore
                end

                D_WAIT: begin
                    if (!rect_busy && !line_busy && !flip_busy)
                        dstate <= D_IDLE;
                end

                default: dstate <= D_IDLE;
            endcase
        end
    end

    assign rect_start = (dstate == D_START) && (op_q == OP_RECT);
    assign line_start = (dstate == D_START) && (op_q == OP_LINE);
    assign flip_req   = (dstate == D_START) && (op_q == OP_FLIP);

    assign cmd_busy = (dstate != D_IDLE) || !fifo_empty;

    assign fb_we_a   = active_sel ? line_we   : rect_we;
    assign fb_addr_a = active_sel ? line_addr : rect_addr;
    assign fb_din_a  = active_sel ? line_din  : rect_din;

endmodule
