document.addEventListener("DOMContentLoaded", () => {
  // --- State ---
  let currentQuery = "";

  // --- Elements ---
  const tabs = document.querySelectorAll(".tab-btn");
  const tabContents = document.querySelectorAll(".tab-content");

  const tsUrlInput = document.getElementById("triplestore-url");
  const llmUrlInput = document.getElementById("llm-url");
  const llmModelInput = document.getElementById("llm-model");

  const btnCheckTs = document.getElementById("btn-check-ts");
  const btnCheckLlm = document.getElementById("btn-check-llm");
  const tsStatus = document.getElementById("ts-status");
  const llmStatus = document.getElementById("llm-status");

  const overlay = document.getElementById("loading-overlay");
  const overlayText = document.getElementById("loading-text");

  // --- Tab Switching ---
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      tabs.forEach((t) => t.classList.remove("active"));
      tabContents.forEach((c) => c.classList.remove("active"));

      tab.classList.add("active");
      document.getElementById(tab.dataset.target).classList.add("active");
    });
  });

  // --- API Calls ---
  async function apiCall(endpoint, data) {
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "API Error");
      return result;
    } catch (error) {
      alert(`Error: ${error.message}`);
      throw error;
    }
  }

  function showLoading(text) {
    overlayText.textContent = text;
    overlay.classList.remove("hidden");
  }

  function hideLoading() {
    overlay.classList.add("hidden");
  }

  // --- Connection Checks ---
  btnCheckTs.addEventListener("click", async () => {
    tsStatus.className = "status-indicator";
    try {
      await apiCall("/api/check-endpoint", { endpoint: tsUrlInput.value });
      tsStatus.classList.add("status-ok");
    } catch {
      tsStatus.classList.add("status-error");
    }
  });

  btnCheckLlm.addEventListener("click", async () => {
    llmStatus.className = "status-indicator";
    try {
      await apiCall("/api/check-llm", { endpoint: llmUrlInput.value });
      llmStatus.classList.add("status-ok");
    } catch {
      llmStatus.classList.add("status-error");
    }
  });

  // --- Execution ---
  const btnExecuteCurrent = document.getElementById("btn-execute-current");
  btnExecuteCurrent.addEventListener("click", async () => {
    if (!currentQuery) {
      alert("No hay query activa para ejecutar");
      return;
    }
    showLoading("Ejecutando query...");
    try {
      const res = await apiCall("/api/execute", {
        query: currentQuery,
        endpoint: tsUrlInput.value,
      });
      renderResults(res);
    } finally {
      hideLoading();
    }
  });

  function renderResults(res) {
    const thead = document.getElementById("results-thead-tr");
    const tbody = document.getElementById("results-tbody");
    const timeBadge = document.getElementById("execution-time");

    thead.innerHTML = "";
    tbody.innerHTML = "";

    timeBadge.textContent = `${res.execution_time_ms.toFixed(2)}ms`;
    timeBadge.classList.remove("hidden");

    if (!res.results || res.results.length === 0) {
      thead.innerHTML = "<th>Sin resultados</th>";
      return;
    }

    if (res.type === "SELECT") {
      // Headers
      res.variables.forEach((v) => {
        const th = document.createElement("th");
        th.textContent = `?${v}`;
        thead.appendChild(th);
      });

      // Rows
      res.results.forEach((row) => {
        const tr = document.createElement("tr");
        res.variables.forEach((v) => {
          const td = document.createElement("td");
          td.textContent = row[v] ? row[v].value : "";
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    } else if (res.type === "ASK") {
      thead.innerHTML = "<th>Boolean</th>";
      tbody.innerHTML = `<tr><td>${res.results[0].boolean}</td></tr>`;
    }
  }

  // --- Tab 1: Algebra ---
  document.getElementById("btn-analyze").addEventListener("click", async () => {
    const query = document.getElementById("algebra-input").value;
    currentQuery = query;
    showLoading("Generando árbol...");
    try {
      const res = await apiCall("/api/algebra", { query });
      renderTree(res.tree, "#tree-container-algebra");
    } finally {
      hideLoading();
    }
  });

  // --- Tab 2: Optimize ---
  document
    .getElementById("btn-optimize")
    .addEventListener("click", async () => {
      const query = document.getElementById("optimize-input").value;
      showLoading("Optimizando query con LLM...");
      try {
        const res = await apiCall("/api/optimize", {
          query: query,
          endpoint: tsUrlInput.value,
          llm_endpoint: llmUrlInput.value,
          llm_model: llmModelInput.value,
          max_iterations: 5,
        });

        document.getElementById("optimized-query-output").textContent =
          res.best_query;
        currentQuery = res.best_query;

        if (res.best_query_algebra) {
          renderTree(res.best_query_algebra, "#tree-container-optimize");
        }

        renderTimeline(res.iterations);
      } finally {
        hideLoading();
      }
    });

  function renderTimeline(iterations) {
    const container = document.getElementById("optimization-timeline");
    container.classList.remove("hidden");
    container.innerHTML = "<h4>Historial de Iteraciones</h4>";

    iterations.forEach((it) => {
      const div = document.createElement("div");
      div.className = `timeline-item ${it.status === "new_best" || it.status === "baseline" ? "best" : ""} ${!it.valid ? "failed" : ""}`;

      let statusText = it.status;
      if (it.status === "baseline") statusText = "Original";
      else if (it.status === "new_best") statusText = "✅ Mejorada";
      else if (it.status === "slower") statusText = "⏳ Más lenta";
      else if (it.status === "invalid_results")
        statusText = "❌ Resultados distintos";

      div.innerHTML = `
                <div class="timeline-meta">
                    <span>Iteración ${it.iteration} - ${statusText}</span>
                    <span>${it.execution_time_ms ? it.execution_time_ms.toFixed(2) + "ms" : "-"}</span>
                </div>
            `;
      container.appendChild(div);
    });
  }

  // --- Tab 3: NL to SPARQL ---
  document
    .getElementById("btn-nl-generate")
    .addEventListener("click", async () => {
      const text = document.getElementById("nl-input").value;

      const statusContainer = document.getElementById("nl-status-container");
      statusContainer.classList.remove("hidden");

      try {
        const res = await apiCall("/api/nl-to-sparql", {
          text: text,
          endpoint: tsUrlInput.value,
          llm_endpoint: llmUrlInput.value,
          llm_model: llmModelInput.value,
        });

        document.getElementById("nl-query-output").textContent =
          res.optimized_query || res.generated_query;
        currentQuery = res.optimized_query || res.generated_query;

        if (
          res.optimization_details &&
          res.optimization_details.best_query_algebra
        ) {
          renderTree(
            res.optimization_details.best_query_algebra,
            "#tree-container-nl",
          );
        } else if (res.generated_algebra) {
          renderTree(res.generated_algebra, "#tree-container-nl");
        }

        if (res.execution_results) {
          renderResults(res.execution_results);
        }
      } finally {
        statusContainer.classList.add("hidden");
      }
    });

  // --- D3 Tree Visualization ---
  function renderTree(treeData, containerSelector) {
    const container = document.querySelector(containerSelector);
    container.innerHTML = ""; // Clear previous

    if (!treeData) return;

    const containerWidth = container.clientWidth;
    const containerHeight = container.clientHeight;
    const margin = { top: 40, right: 120, bottom: 40, left: 120 };

    // Create SVG with proper viewBox for zooming/pan
    const svg = d3
      .select(containerSelector)
      .append("svg")
      .attr("width", "100%")
      .attr("height", "100%")
      .attr("viewBox", `0 0 ${containerWidth} ${containerHeight}`)
      .call(
        d3.zoom().on("zoom", function (event) {
          svg.select("g.main-group").attr("transform", event.transform);
        }),
      )
      .append("g")
      .attr("class", "main-group")
      .attr("transform", `translate(${margin.left}, ${margin.top})`);

    // Create hierarchy
    const root = d3.hierarchy(treeData);

    // Get all nodes and calculate actual heights
    const nodeHeights = new Map();
    root.each((d) => {
      let h = 50; // base height
      if (d.data.description) h += 18;
      if (d.data.attributes) {
        const keys = Object.keys(d.data.attributes);
        if (keys.length > 0) h += keys.length * 14 + 8;
      }
      nodeHeights.set(d, h);
    });

    // Count descendants for proper Y spacing
    root.each((d) => {
      d.ySpread = nodeHeights.get(d);
    });

    // Create tree layout with proper separation
    // Use separation function to ensure nodes don't overlap
    const treeLayout = d3
      .tree()
      .nodeSize([300, 180]) // [width, height] - but separation overrides this
      .separation((a, b) => {
        // Get the max height of both nodes to ensure spacing
        const aH = nodeHeights.get(a) || 80;
        const bH = nodeHeights.get(b) || 80;
        const heightDiff = Math.max(aH, bH);
        // Add extra space if nodes are wide
        const widthFactor = a.parent === b.parent ? 1.2 : 1.5;
        return ((heightDiff + 60) / 90) * widthFactor;
      });

    treeLayout(root);

    // Calculate bounds of the tree
    const nodes = root.descendants();
    const links = root.links();

    let minX = Infinity,
      maxX = -Infinity;
    let minY = Infinity,
      maxY = -Infinity;

    nodes.forEach((d) => {
      const halfWidth = 110; // half of box width
      const halfHeight = nodeHeights.get(d) / 2;
      minX = Math.min(minX, d.x - halfWidth);
      maxX = Math.max(maxX, d.x + halfWidth);
      minY = Math.min(minY, d.y - halfHeight);
      maxY = Math.max(maxY, d.y + halfHeight);
    });

    // Calculate scale to fit tree in container
    const treeWidth = maxX - minX + margin.left + margin.right + 40;
    const treeHeight = maxY - minY + margin.top + margin.bottom + 40;

    const scaleX = containerWidth / treeWidth;
    const scaleY = containerHeight / treeHeight;
    const scale = Math.min(scaleX, scaleY, 1.5); // cap at 1.5x

    // Center offset
    const offsetX = (containerWidth - (maxX + minX) * scale) / 2 - minX * scale;
    const offsetY =
      (containerHeight - (maxY + minY) * scale) / 2 - minY * scale;

    // Apply initial transform to center the tree
    svg
      .select("g.main-group")
      .attr(
        "transform",
        `translate(${offsetX + margin.left}, ${offsetY + margin.top}) scale(${scale})`,
      );

    // Lines (links)
    svg
      .select("g.main-group")
      .selectAll(".link")
      .data(links)
      .enter()
      .append("path")
      .attr("class", "link")
      .attr(
        "d",
        d3
          .linkVertical()
          .x((d) => d.x)
          .y((d) => d.y),
      )
      .attr("fill", "none")
      .attr("stroke", "#666")
      .attr("stroke-width", 1.5);

    // Nodes group
    const node = svg
      .select("g.main-group")
      .selectAll(".node")
      .data(nodes)
      .enter()
      .append("g")
      .attr("class", "node")
      .attr("transform", (d) => `translate(${d.x},${d.y})`);

    // Node Box with dynamic height
    node
      .append("rect")
      .attr("width", 220)
      .attr("height", (d) => nodeHeights.get(d) || 50)
      .attr("x", -110)
      .attr("y", (d) => -(nodeHeights.get(d) || 50) / 2)
      .attr("rx", 6)
      .attr("ry", 6);

    // Node Title
    node
      .append("text")
      .attr("class", "node-type")
      .attr("dy", 0)
      .attr("text-anchor", "middle")
      .style("font-weight", "bold")
      .text((d) => d.data.name);

    // Node Description and Attributes
    node.each(function (d) {
      const textGroup = d3.select(this);
      const h = nodeHeights.get(d) || 50;
      let currentY = -h / 2 + 25;

      if (d.data.description) {
        textGroup
          .append("text")
          .attr("class", "node-desc")
          .attr("dy", currentY)
          .attr("x", 0)
          .attr("text-anchor", "middle")
          .style("fill", "var(--accent)")
          .style("font-size", "11px")
          .style("font-weight", "600")
          .text(d.data.description);
        currentY += 18;
      }

      if (d.data.attributes) {
        const attrs = Object.entries(d.data.attributes);
        attrs.forEach((attr, i) => {
          let val = attr[1];
          // Truncate if too long
          if (Array.isArray(val)) {
            val = val.length > 0 ? `[${val.length} items]` : "[]";
          } else if (typeof val === "string" && val.length > 25) {
            val = val.substring(0, 22) + "...";
          }
          textGroup
            .append("text")
            .attr("class", "node-attr")
            .attr("dy", currentY + i * 14)
            .attr("x", -100)
            .attr("text-anchor", "start")
            .text(`${attr[0]}: ${val}`);
        });
      }
    });
  }
});
