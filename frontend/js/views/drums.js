const ViewDrums = {
  emits: ["msg"],
  data() {
    return { drums: [], meta: null };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const d = await BarkApi.drums();
        this.drums = d.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    loadTag(load) {
      const n = Number(load) || 0;
      if (n <= 0) return "";
      return n > 60 ? "bad" : "ok";
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>转鼓台账</h3>
      <p style="font-size:0.8rem;color:#8a9468;line-height:1.6">
        负荷栏只认「已升正」的加脂行；影子草案与争用痕不计入负荷。
        同一鼓次 formal_rows 与加脂正式区行数同源。
      </p>
      <table class="data">
        <thead><tr><th>鼓次</th><th>容量%</th><th>状态</th><th>批次</th><th>升正席</th><th>正式加脂行</th><th>加脂%</th><th>负荷%</th><th>草案</th><th>争用痕</th></tr></thead>
        <tbody>
          <tr v-for="d in drums" :key="d.drum_code">
            <td>{{ d.drum_code }}</td>
            <td>{{ d.capacity_pct }}</td>
            <td>{{ d.status }}</td>
            <td>{{ d.batch_id || '—' }}</td>
            <td><span class="tag" :class="d.fed?'ok':'wait'">{{ d.fat_side || '未加脂' }}</span></td>
            <td>{{ d.formal_rows }}</td>
            <td>{{ d.fat_pct }}</td>
            <td><span class="tag" :class="loadTag(d.load_pct)">{{ d.load_pct }}</span></td>
            <td>{{ d.draft_rows }}</td>
            <td>{{ d.contention_rows }}</td>
          </tr>
        </tbody>
      </table>
      <button class="btn" style="margin-top:12px" @click="reload">刷新</button>
    </div>
  </div>
  `,
};
