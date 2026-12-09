"""Compile exact driver function against register stubs, no kernel/hardware writes."""
import pathlib, subprocess, sys, tempfile

source = pathlib.Path(sys.argv[1]).read_text()
start = source.index("void mt7603_beacon_set_timer(")
fn = source[start:source.index("\n}", start)+2]
preamble = r"""
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
typedef uint32_t u32;
struct mt76_dev { unsigned beacon_mask; unsigned beacon_int; };
struct mt7603_dev { struct mt76_dev mt76; };
#define BIT(x) (1u << (x))
#define MT7603_PRE_TBTT_TIME 100
#define MT_TBTT_PERIOD 65535
#define MT_TBTT_CAL_ENABLE (1u<<31)
#define MT_TBTT 1
#define MT_TBTT_TIMER_CFG 2
#define MT_ARB_SCR 3
#define MT_ARB_SCR_BCNQ_OPMODE_MASK 1
#define MT_BCNQ_OPMODE_AP 1
#define MT_ARB_SCR_TBTT_BCN_PRIO 2
#define MT_ARB_SCR_TBTT_BCAST_PRIO 4
#define MT_HW_INT_MASK(x) (10+x)
#define MT_INT_MAC_IRQ3 8
#define MT_PRE_TBTT 20
#define MT_HW_INT3_PRE_TBTT0 1
#define MT_HW_INT3_TBTT0 2
#define MT_WF_ARB_BCN_START 21
#define MT_WF_ARB_BCN_START_BSSn(x) BIT(x)
#define MT_WF_ARB_BCN_START_BSS0n(x) BIT(x)
#define MT_LPON_SBTOR(x) (30+x)
#define MT_LPON_SBTOR_SUB_BSS_EN 1
#define FIELD_PREP(mask,v) ((v)&(mask))
static unsigned period, writes, stopped;
static void mt76_wr(struct mt7603_dev *d, unsigned reg, unsigned value) {
 if (reg==MT_TBTT) { period=value&MT_TBTT_PERIOD; writes++; }
}
#define mt76_set(...) ((void)0)
#define mt76_clear(...) ((void)0)
#define mt76_rmw_field(...) ((void)0)
#define mt7603_irq_enable(...) ((void)0)
#define mt7603_irq_disable(...) (stopped++)
"""
tests = r"""
int main(void) {
 struct mt7603_dev d = {0};
 mt7603_beacon_set_timer(&d,0,100); assert(period==100 && d.mt76.beacon_mask==1);
 mt7603_beacon_set_timer(&d,1,100); assert(period==100 && d.mt76.beacon_mask==3);
 mt7603_beacon_set_timer(&d,1,0); assert(period==100 && d.mt76.beacon_mask==1);
 mt7603_beacon_set_timer(&d,1,200); assert(period==200 && d.mt76.beacon_mask==3);
 mt7603_beacon_set_timer(&d,0,0); assert(period==200 && d.mt76.beacon_mask==2);
 unsigned n=writes;
 mt7603_beacon_set_timer(&d,-1,0); assert(writes==n && stopped==1 && d.mt76.beacon_mask==2);
 mt7603_beacon_set_timer(&d,-1,200); assert(period==200 && writes==n+1);
 mt7603_beacon_set_timer(&d,1,0); assert(writes==n+1 && stopped==2 && d.mt76.beacon_mask==0);
 puts("MT7603_NATIVE_BEACON_TIMER_8_TRANSITIONS=PASS");
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    p=pathlib.Path(tmp)
    (p/"test.c").write_text(preamble+fn+tests)
    subprocess.run(["cc","-std=c99","-O2",str(p/"test.c"),"-o",str(p/"test")],check=True)
    subprocess.run([str(p/"test")],check=True,timeout=5)
