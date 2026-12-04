const ViewFat = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      drums: [],
      doses: [],
      contention: [],
      selected: "",
      form: { side: "甲席", drum: "", pct: 3.0, note: "" },
    };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [d, f, c] = await Promise.all([
          BarkApi.drums(),
          BarkApi.fatDoses(this.form.drum || ""),
          BarkApi.fatContention(this.form.drum || ""),
        ]);
        this.drums = d.items || [];
        this.doses = f.items || [];
        this.contention = c.items || [];
        if (!this.form.drum && this.drums.length) this.form.drum = this.drums[0].drum_code;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async pick(drum) {
      this.form.drum = drum;
      await this.reload();
    },
    async submit() {
      if (!this.form.drum) {
        this.$emit("msg", "请选择鼓次");
        return;
      }
      try {
        const r = await BarkApi.fatDose({
          side: this.form.side,
          drum: this.form.drum,
          pct: Number(this.form.pct),
          note: this.form.note,
        });
        const item = r.item || {};
        this.$emit(
          "msg",
          item.state === "contention"
            ? `${this.form.side} 争用败方：已由 ${r.winner} 升正，本席只留争用痕`
            : `${this.form.side} 已落影子草案，正式加脂栏冻结待齐套`
        );
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    zoneLabel(z) {
      return z === "formal" ? "正式" : z === "draft" ? "影子草案" : z;
    },
    stateLabel(s) {
      return { pending: "待齐套", held: "持锁待复核", formal: "已升正", contention: "争用败方" }[s] || s;
    },
  },
  template: `
  <div>
    <div class="flow-chain">
      <span>加脂计量</span><span class="sep">→</span>
      <span>影子草案</span><span class="sep">→</span>
      <span>加脂鼓次互斥</span><span class="sep">→</span>
      <span>升正正式区</span>
    </div>
    <div class="panel">
      <h3>鼓次负荷（只认升正方）</h3>
      <table class="data">
        <thead><tr><th>鼓次</th><th>状态</th><th>升正席</th><th>正式加脂行</th><th>加脂%</th><th>影子草案</th><th>争用痕</th><th>负荷%</th><th></th></tr></thead>
        <tbody>
          <tr v-for="d in drums" :key="d.drum_code">
            <td>{{ d.drum_code }}</td>
            <td>{{ d.status }}</td>
            <td><span class="tag" :class="d.fed?'ok':''">{{ d.fat_side || '—' }}</span></td>
            <td>{{ d.formal_rows }}</td>
            <td>{{ d.fat_pct }}</td>
            <td>{{ d.draft_rows }}</td>
            <td>{{ d.contention_rows }}</td>
            <td>{{ d.load_pct }}</td>
            <td><button class="btn btn-ghost" @click="pick(d.drum_code)">查看</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>加脂计量 · 同鼓次双席</h3>
      <div class="row" v-if="canWrite">
        <label>席位<select v-model="form.side"><option>甲席</option><option>乙席</option></select></label>
        <label>鼓次<select v-model="form.drum">
          <option v-for="d in drums" :key="d.drum_code" :value="d.drum_code">{{ d.drum_code }}</option></select></label>
        <label>加脂%<input type="number" step="0.1" v-model.number="form.pct"/></label>
        <label>备注<input v-model="form.note"/></label>
        <button class="btn" @click="submit">提交计量</button>
      </div>
      <p v-else style="color:#8a9468;font-size:0.82rem">只读账号仅可查看加脂草案与争用痕。</p>
      <table class="data" style="margin-top:12px">
        <thead><tr><th>#</th><th>鼓次</th><th>席位</th><th>加脂%</th><th>区</th><th>态</th><th>操作者</th></tr></thead>
        <tbody>
          <tr v-for="x in doses" :key="x.id">
            <td>{{ x.id }}</td><td>{{ x.drum_code }}</td><td>{{ x.side }}</td><td>{{ x.pct }}</td>
            <td><span class="tag" :class="x.zone==='formal'?'ok':'wait'">{{ zoneLabel(x.zone) }}</span></td>
            <td><span class="tag" :class="x.state==='contention'?'bad':''">{{ stateLabel(x.state) }}</span></td>
            <td>{{ x.operator }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>争用痕</h3>
      <table class="data">
        <thead><tr><th>#</th><th>鼓次</th><th>互斥名</th><th>胜方</th><th>败方</th><th>缘由</th><th>时间</th></tr></thead>
        <tbody>
          <tr v-for="c in contention" :key="c.id">
            <td>{{ c.id }}</td><td>{{ c.drum_code }}</td><td>{{ c.mutex_kind }}</td>
            <td>{{ c.winner_side }}</td><td><span class="tag bad">{{ c.loser_side }}</span></td>
            <td>{{ c.reason }}</td><td>{{ c.logged_at }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  `,
};
