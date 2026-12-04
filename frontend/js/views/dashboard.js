const ViewDashboard = {
  emits: ["msg"],
  data() {
    return { stats: {}, meta: null, overview: { fat_drums: [] } };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [d, m, o] = await Promise.all([
          BarkApi.dashboard(),
          BarkApi.meta(),
          BarkApi.overview(),
        ]);
        this.stats = d.data || {};
        this.meta = m;
        this.overview = o.data || { fat_drums: [] };
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    fedRows() {
      return (this.overview.fat_drums || []).filter((x) => x.fed);
    },
    pendingRows() {
      return (this.overview.fat_drums || []).filter((x) => !x.fed && x.draft_rows > 0);
    },
  },
  template: `
  <div>
    <div class="flow-chain">
      <span>生皮入池</span><span class="sep">→</span>
      <span>浸酸测值</span><span class="sep">→</span>
      <span>鞣液封存</span><span class="sep">→</span>
      <span>鞣制结批</span><span class="sep">→</span>
      <span>加脂计量</span><span class="sep">→</span>
      <span>厚度检选</span><span class="sep">→</span>
      <span>成革库位</span><span class="sep">→</span>
      <span>裁样发运</span>
    </div>
    <div class="panel">
      <h3>台账概览</h3>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.hide_lots || 0 }}</div><div class="lbl">生皮批次</div></div>
        <div class="stat-card"><div class="num">{{ stats.pools || 0 }}</div><div class="lbl">入池单</div></div>
        <div class="stat-card"><div class="num">{{ stats.sealed_recipes || 0 }}</div><div class="lbl">已封存配方</div></div>
        <div class="stat-card"><div class="num">{{ stats.formal_batches || 0 }}</div><div class="lbl">正式结批</div></div>
        <div class="stat-card"><div class="num">{{ stats.passed_gauge || 0 }}</div><div class="lbl">合格检厚</div></div>
        <div class="stat-card"><div class="num">{{ stats.cut_orders || 0 }}</div><div class="lbl">发运单</div></div>
      </div>
      <button class="btn" style="margin-top:12px" @click="reload">刷新</button>
    </div>
    <div class="panel">
      <h3>已加脂鼓次（只计正式升正）</h3>
      <table class="data">
        <thead><tr><th>鼓次</th><th>升正席</th><th>正式加脂行</th><th>加脂%</th><th>影子草案</th><th>争用痕</th></tr></thead>
        <tbody>
          <tr v-for="x in fedRows()" :key="x.drum">
            <td>{{ x.drum }}</td>
            <td><span class="tag ok">{{ x.formal_side }}</span></td>
            <td>{{ x.formal_rows }}</td>
            <td>{{ x.formal_pct }}</td>
            <td>{{ x.draft_rows }}</td>
            <td>{{ x.contention_rows }}</td>
          </tr>
          <tr v-if="!fedRows().length"><td colspan="6" style="color:#8a9468">暂无已升正加脂鼓次</td></tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>待升正鼓次（影子草案，不计入已加脂）</h3>
      <table class="data">
        <thead><tr><th>鼓次</th><th>影子草案</th><th>争用痕</th><th>状态</th></tr></thead>
        <tbody>
          <tr v-for="x in pendingRows()" :key="x.drum">
            <td>{{ x.drum }}</td>
            <td><span class="tag wait">{{ x.draft_rows }}</span></td>
            <td>{{ x.contention_rows }}</td>
            <td>{{ x.status }}</td>
          </tr>
          <tr v-if="!pendingRows().length"><td colspan="4" style="color:#8a9468">无待升正草案</td></tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="meta">
      <h3>系统元信息</h3>
      <p style="font-size:0.88rem;line-height:1.7;color:#e8dcc8">
        {{ meta.name }} · {{ meta.domain }} / {{ meta.subdomain }}<br/>
        端口 {{ meta.port }} · 不变量：{{ (meta.invariants||[]).join('；') }}
      </p>
    </div>
  </div>
  `,
};
