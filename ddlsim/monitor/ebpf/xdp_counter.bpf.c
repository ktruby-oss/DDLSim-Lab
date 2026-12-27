// SPDX-License-Identifier: GPL-2.0 OR MIT
// Counts ingress packets and bytes per protocol, then passes every packet.
#include <linux/bpf.h>
#include <linux/if_ether.h>
#include <linux/in.h>
#include <linux/ip.h>

#define SEC(name) __attribute__((section(name), used))

static void *(*bpf_map_lookup_elem)(void *map, const void *key) = (void *)1;

enum { SLOT_TOTAL, SLOT_TCP, SLOT_UDP, SLOT_ICMP, SLOT_OTHER, SLOT_COUNT };

struct counter {
    __u64 packets;
    __u64 bytes;
};

struct {
    int (*type)[BPF_MAP_TYPE_PERCPU_ARRAY];
    int (*max_entries)[SLOT_COUNT];
    __u32 *key;
    struct counter *value;
} pkt_stats SEC(".maps");

static __inline void add(__u32 slot, __u64 bytes)
{
    struct counter *counter = bpf_map_lookup_elem(&pkt_stats, &slot);

    if (counter) {
        counter->packets += 1;
        counter->bytes += bytes;
    }
}

SEC("xdp")
int ddlsim_xdp(struct xdp_md *ctx)
{
    void *data = (void *)(long)ctx->data;
    void *data_end = (void *)(long)ctx->data_end;
    __u64 length = data_end - data;
    struct ethhdr *eth = data;
    struct iphdr *ip = data + sizeof(*eth);
    __u32 slot = SLOT_OTHER;

    add(SLOT_TOTAL, length);
    if ((void *)(ip + 1) <= data_end && eth->h_proto == __builtin_bswap16(ETH_P_IP)) {
        if (ip->protocol == IPPROTO_TCP)
            slot = SLOT_TCP;
        else if (ip->protocol == IPPROTO_UDP)
            slot = SLOT_UDP;
        else if (ip->protocol == IPPROTO_ICMP)
            slot = SLOT_ICMP;
    }
    add(slot, length);
    return XDP_PASS;
}

char LICENSE[] SEC("license") = "Dual MIT/GPL";
