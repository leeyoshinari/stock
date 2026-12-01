function get_stock_figure(code) {
    show_modal_cover();
    let userId = localStorage.getItem('userId') || defaultUserId;
    fetch(`${prefix}/get?code=${code}&userId=${userId}`)
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                let figure = document.getElementById("figure");
                figure.style.width = parseInt(document.body.clientWidth * 0.85) + 'px';
                figure.style.height = '';
                figure.removeAttribute("_echarts_instance_");
                figure.innerHTML = '';
                let profit = '';
                let isEtf = false;
                if (data.data.shares) {
                    profit = ` - 成本: ${data.data.cost}元, 数量: ${data.data.shares}股, 利润: ${data.data.profit}元`;
                }
                let region_str = ` - ${data.data.region}`;
                if (code.startsWith("1") || code.startsWith("5")){
                    region_str = '';
                    isEtf = true;
                    figure.style.height = '520px';
                }
                let title = `${data.data.name} - ${code}${region_str} - ${data.data.industry}${profit}`;
                let stockChart = echarts.init(figure);
                plot_k_line(stockChart, isEtf, title, data.data.x, data.data.price, data.data.volume, data.data.ma_five, data.data.ma_ten, data.data.ma_twenty, data.data.qrr, data.data.diff, data.data.dea, data.data.macd, data.data.k, data.data.d, data.data.j, data.data.total_shares, data.data.premium, data.data.turnover_rate, data.data.fund, data.data.boll_up, data.data.boll_low, data.data.capital, data.data.coord);
                document.getElementsByClassName("stock-chart")[0].style.display = "flex";
            }
        })
        .finally(() => {close_modal_cover();})
}

function get_stock_real_figure(code) {
    show_modal_cover();
    fetch(`${prefix}/query/day/k?code=${code}`)
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                let region_str = ` - ${data.data.region}`;
                if (code.startsWith("1") || code.startsWith("5")){
                    region_str = '';
                }
                let title = `${data.data.name} - ${code}${region_str} - ${data.data.industry}`;
                let figure = document.getElementById("figure");
                figure.style.width = parseInt(document.body.clientWidth * 0.85) + 'px';
                figure.style.height = '500px';
                figure.removeAttribute("_echarts_instance_")
                figure.innerHTML = '';
                let stockChart = echarts.init(figure);
                plot_minute_line(stockChart, title, data.data.x, data.data.price, data.data.price_avg, data.data.volume);
                document.getElementsByClassName("stock-chart")[0].style.display = "flex";
            }
        })
        .finally(() => {close_modal_cover();})
}

function show_ai_result(code, name) {
    show_modal_cover();
    const userId = localStorage.getItem('userId') || defaultUserId;
    fetch(`${prefix}/getAnalysis?code=${code}&userId=${userId}`)
        .then(res => res.json())
        .then(data => {
            if (!data.success) {
                alert(data.msg);
                return;
            }
            let s = `<div id="stock-info" style="font-size:larger;font-weight:bold;">${code} - ${name}</div>`;
            if (data.data.hold && data.data.hold?.price) {
                s += `<div style="display:block;"><span style="font-weight:bold;">当前持仓: </span><span style="font-weight:bold;margin-left:20px;">成本: </span><span>${data.data.hold.price.toFixed(3)}</span><span style="margin-left:20px;">股数: </span><span>${data.data.hold.shares}</span></div>`;
            }
            try {
                data.data.analysis.forEach(item => {
                    const d = JSON.parse(item.content);
                    const operation = d.action_plan.operation
                    let share = '';
                    if (operation !== '不操作') {
                        share = `<span style="font-weight:bold;margin-left:20px;">股数: </span><span id="stock-rank">${d.action_plan.operation_shares}</span>`;
                    }
                    s += `<hr style="width:100%;"><div style="display:block;"><span style="font-weight:bold;">${d.date} 评级: </span><span id="stock-rank" style="color:red;">${d.rating}</span><span style="font-weight:bold;margin-left:20px;">操作: </span><span id="stock-rank" style="color:red;">${operation}</span>${share}</div>
                    <div style="display:block;"><span style="font-weight:bold;">核心观点: </span><span id="stock-core-text">${d.core_logic.replace('\\n', '\n')}</span></div>
                    <div style="display:block;"><span style="font-weight:bold;">详细分析: </span><span id="stock-detail-text">${d.detailed_analysis.replace('\\n', '\n')}</span></div>
                    <div style="display:block;"><span style="font-weight:bold;">风险点: </span><span id="stock-risk">${d.risk_warning.replace('\\n', '\n')}</span></div>
                    <div style="display:block;"><span style="font-weight:bold;">操作理由: </span><span id="stock-core-text">${d.action_plan.operation_reason.replace('\\n', '\n')}</span></div>
                    <div style="display:block;"><span style="font-weight:bold;">点位: </span><span id="stock-position">${d.action_plan.stop_loss_profit}</span></div>`;
                })
            } catch (error) {
                data.data.analysis.forEach(item => {
                    const d = JSON.parse(item.content);
                    let share = '';
                    if (d.shares > 99) {
                        share = `<span style="font-weight:bold;margin-left:20px;">价格: </span><span id="stock-rank">${d.price}</span><span style="font-weight:bold;margin-left:20px;">股数: </span><span id="stock-rank">${d.shares}</span>`;
                    }
                    s += `<hr style="width:100%;"><div style="display:block;"><span style="font-weight:bold;">${d.day} Score: </span><span id="stock-rank" style="color:red;">${d.score}</span>${share}</div>
                    <div style="display:block;"><span style="font-weight:bold;">逻辑: </span><span id="stock-core-text">${d.reasons.replace('\\n', '\n')}</span></div>`;
                })
            }
            document.getElementById("data-tips").innerHTML = s;
            document.getElementById("data-tips").style.width = '';
            document.getElementsByClassName("stock-data")[0].style.display = "flex";
        })
        .finally(() => {close_modal_cover();})
}

function show_modal_cover() {document.querySelectorAll('.modal_cover')[0].style.display = 'flex';document.querySelectorAll('.modal_cover>.modal_gif')[0].style.display = 'flex';}
function close_modal_cover() {document.querySelectorAll('.modal_cover')[0].style.display = 'none';document.querySelectorAll('.modal_cover>.modal_gif')[0].style.display = 'none';}

const overlay = document.querySelector('.stock-chart');
overlay.addEventListener('click', function(event) {
  if (event.target === overlay) {overlay.style.display = 'none';}
});

const overlay_data = document.querySelector('.stock-data');
overlay_data.addEventListener('click', function(event) {
  if (event.target === overlay_data) {overlay_data.style.display = 'none';}
});