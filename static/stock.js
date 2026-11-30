const pageSize = 20;
const defaultUserId = "99";
const showFlag = window.location.href.endsWith("trump");
let page = 1;
const originalFetch = window.fetch;
window.fetch = function(url, options = {}) {
  const defaultHeaders = {'referered': localStorage.getItem("pwd")};
  const headers = {...defaultHeaders,...(options.headers || {})};
  return originalFetch(url, {...options,headers});
};
function watchInput(el, callback, delay = 500) {
  let timer = null, composing = false;
  const fire = e => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      callback({
        value: el.value ?? el.innerText,
        type: e.inputType || e.type
      });
    }, delay);
  };
  el.addEventListener('compositionstart', () => composing = true);
  el.addEventListener('compositionend', e => { composing = false; fire(e); });
  el.addEventListener('input', e => { if (!composing) fire(e); });
}
// document.addEventListener('keypress', function(event) {
//     if (event.key === 'Enter') {
//         page = 1; getStockList();
//     }
// });

document.getElementById("pre-page").addEventListener("click", () => {
    page -= 1;
    if (page <= 1) {
        document.getElementById("pre-page").disabled = 'true';
        document.getElementById("next-page").disabled = '';
    }
    getStockList();
})

document.getElementById("next-page").addEventListener("click", () => {
    page += 1;
    if (page > 1) {
        document.getElementById("pre-page").disabled = '';
    }
    getStockList();
})

function getStockRegion(code) {
    if (code.startsWith("60") || code.startsWith("68") || code.startsWith("5")) {
        return "sh"
    } else {
        return "sz"
    }
}

function getStockList() {
    let filter = document.getElementById("filter-by").value;
    // let region = document.getElementById("stock-region").value;
    let industry = document.getElementById("stock-industry").value;
    let concept = document.getElementById("stock-concept").value;
    let url = prefix + `/stock/list?pageSize=${pageSize}&page=${page}`;
    let stock_name = document.getElementById("stock-name").value;
    let stock_code = document.getElementById("stock-code").value;
    let order_by = document.getElementById("order-by").value;
    let userId = localStorage.getItem('userId') || defaultUserId;
    if (stock_code && stock_code.trim()) {
        url = url + `&code=${stock_code}`;
    }
    if (stock_name && stock_name.trim()) {
        url = url + `&name=${stock_name}`;
    }
    if (filter && filter.trim()) {
        url = url + `&filter=${filter}`;
    }
    // if (region && region.trim()) {
    //     url = url + `&region=${region}`;
    // }
    if (industry && industry.trim()) {
        url = url + `&industry=${industry}`;
    }
    if (concept && concept.trim()) {
        url = url + `&concept=${concept}`;
    }
    if (order_by && order_by.trim()) {
        url = url + `&sortField=${order_by}`;
    }
    if (userId && userId.trim()) {
        url = url + `&userId=${userId}`;
    }
    fetch(url)
        .then(res => res.json())
        .then(data => {
            let s = "";
            data.data.forEach(item => {
                let setFlag = ``;
                if (showFlag) {
                    setFlag = `<img id="show-${item.code}" src="${prefix}/static/copy.svg" alt="" onclick="show_stock_filter('${item.code}');" />`;
                }
                s += `<div id="${item.code}" class="item-list"><div><a onclick="get_stock_figure('${item.code}');">${item.name}</a><img id="hold-${item.code}" src="${prefix}/static/copy.svg" alt="" onclick="hold_stock('${item.code}', '${item.name}');" />${setFlag}</div><div><a onclick="get_stock_real_figure('${item.code}');">${item.code}</a><img id="copy-${item.code}" src="${prefix}/static/copy.svg" alt="" /></div>
                      <div>${item.pe_ttm ? item.pe_ttm : '-'}</div><div>${item.pb_ttm ? item.pb_ttm : '-'}</div><div>${item.dividend ? item.dividend + '%' : '-'}</div><div>${item.capital ? item.capital : '-'}</div>
                      <div><img id="shrink-${item.code}" src="${prefix}/static/shrink.svg" alt="" onclick="analysize_stock_ai('${item.code}', '${item.name}');" style="width:20px;" /></div>
                      <div><a target="_blank" href="https://www.xueqiu.com/S/${getStockRegion(item.code)}${item.code}">${item.region}</a></div><div>${item.industry}</div><div id="concept-${item.code}" onclick="show_concept('${item.code}');">${item.concept}</div></div>`;
            })
            document.getElementsByClassName("list")[0].innerHTML = s;
            if (page === parseInt((data.total + pageSize -1) / pageSize)) {
                document.getElementById("next-page").disabled = 'true';
            }
            document.querySelectorAll('[id*="copy-"]').forEach( item => {
                item.addEventListener('click', (event) => {
                    if (navigator.clipboard && window.isSecureContext) {
                        navigator.clipboard.writeText(event.target.id.split('-')[1]);
                    }
                })
            })
        })
}

function change_select() {page = 1;getStockList();}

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

function show_stock_filter(code) {
    let s = `<div class="header">${code}</div><div><div class="title"><label>标签：</label><input type="text" id="filter-values" placeholder="" autocomplete="off"></div><div><button onclick="set_stock_buy('${code}', 'addFilter');">设置</button><button onclick="set_stock_buy('${code}', 'delFilter');">删除</button></div></div>`;
    document.getElementById("data-tips").innerHTML = s;
    document.getElementsByClassName("stock-data")[0].style.display = "flex";
}

// function buy_stocks(code, name) {
//     let s = `<div class="header">${code} - ${name}</div><div><div class="title"><label>时间：</label><input type="datetime-local" id="buy-time" autocomplete="off"></div><div class="title"><label>价格：</label><input type="text" id="buy-price" placeholder="" autocomplete="off"></div><div class="title"><label>卖出时清仓：</label><select id="sell-empty"><option value='1'>清仓卖出</option><option value='0'>不清仓卖出</option></select></div><div style="margin-top:10px;"><button style="float:right;" onclick="set_stock_buy('${code}', 'setBuy');">买入</button><button onclick="set_stock_buy('${code}', 'setSale');">卖出</button></div></div>`;
//     document.getElementById("data-tips").innerHTML = s;
//     document.getElementsByClassName("stock-data")[0].style.display = "flex";
// }

function hold_stock(code, name) {
    let s = `<div class="header">${code} - ${name}</div><div><div class="title"><label>时间：</label><input type="datetime-local" id="buy-time" autocomplete="off"></div><div class="title"><label>价格：</label><input type="text" id="buy-price" placeholder="" autocomplete="off"></div><div class="title"><label>数量：</label><input type="text" id="buy-number" placeholder="" autocomplete="off"></div><div class="title"><label>用户：</label><select id="hold-user" style="width:99px;height:22px;"><option value='2'>用户1</option><option value='1'>小白</option></select></div><div style="margin-top:10px;"><button style="float:right;" onclick="set_stock_hold('${code}', '1');">买入</button><button onclick="set_stock_hold('${code}', '0');">卖出</button></div></div>`;
    document.getElementById("data-tips").innerHTML = s;
    document.getElementsByClassName("stock-data")[0].style.display = "flex";
}

function show_concept(code) {
    let codeEle = document.getElementById('concept-' + code);
    if (code.startsWith("1") || code.startsWith("5")){
        const stockList = JSON.parse(codeEle.innerText);
        let s = '<div style="display:flex;flex-direction:row;flex-wrap:nowrap;justify-content:space-around;"><div>股票名称</div><div>股票代码</div><div>持仓比例</div></div>';
        stockList.forEach(item => {
            s += `<div style="display:flex;flex-direction:row;flex-wrap:nowrap;justify-content:space-around;"><div><a onclick="get_stock_figure('${item.code}');">${item.name}</a></div><div><a onclick="get_stock_real_figure('${item.code}');">${item.code}</a></div><div>${item.ratio}%</div></div>`
        })
        document.getElementById("data-tips").innerHTML = s;
        document.getElementById("data-tips").style.width = '300px';
    } else {
        document.getElementById("data-tips").innerText = code + '\n' + codeEle.innerText;
        document.getElementById("data-tips").style.width = '';
    }
    document.getElementsByClassName("stock-data")[0].style.display = "flex";
}

function analysize_stock_ai(code, name) {
    show_modal_cover();
    let userId = localStorage.getItem('userId') || defaultUserId;
    fetch(`${prefix}/analyzer?code=${code}&userId=${userId}`)
        .then(res => res.json())
        .then(data => {
            if (!data.success) {
                alert(data.msg);
                return;
            }
            const d = data.data;
            let s = `<div id="stock-info" style="font-size:larger;font-weight:bold;">${code} - ${name}</div>`;
            if (d.action_plan.current_position && d.action_plan.current_position?.price) {
                s += `<div style="display:block;"><span style="font-weight:bold;">当前持仓: </span><span style="font-weight:bold;margin-left:20px;">成本: </span><span>${d.action_plan.current_position.price.toFixed(3)}</span><span style="margin-left:20px;">股数: </span><span>${d.action_plan.current_position.shares}</span><span style="margin-left:20px;">市值: </span><span>${d.action_plan.current_position.amount}</span></div>`;
            }
            const operation = d.action_plan.operation
            let share = '';
            if (operation !== '不操作') {
                share = `<span style="font-weight:bold;margin-left:20px;">股数: </span><span id="stock-rank">${d.action_plan.operation_shares}</span>`;
            }
            s += `<div style="display:block;"><span style="font-weight:bold;">评级: </span><span id="stock-rank" style="color:red;">${d.rating}</span><span style="font-weight:bold;margin-left:20px;">操作: </span><span id="stock-rank" style="color:red;">${operation}</span>${share}</div>
            <div style="display:block;"><span style="font-weight:bold;">核心观点: </span><span id="stock-core-text">${d.core_logic.replace('\\n', '\n')}</span></div>
            <div style="display:block;"><span style="font-weight:bold;">详细分析: </span><span id="stock-detail-text">${d.detailed_analysis.replace('\\n', '\n')}</span></div>
            <div style="display:block;"><span style="font-weight:bold;">风险点: </span><span id="stock-risk">${d.risk_warning.replace('\\n', '\n')}</span></div>
            <div style="display:block;"><span style="font-weight:bold;">操作理由: </span><span id="stock-core-text">${d.action_plan.operation_reason.replace('\\n', '\n')}</span></div>
            <div style="display:block;"><span style="font-weight:bold;">点位: </span><span id="stock-position">${d.action_plan.stop_loss_profit}</span></div>`;
            document.getElementById("data-tips").innerHTML = s;
            document.getElementsByClassName("stock-data")[0].style.display = "flex";
        })
        .finally(() => {close_modal_cover();})
}

function set_stock_buy(code, operate_type) {
    let data = { code, operate_type };
    // if (operate_type === "setBuy" || operate_type === "setSale") {
    //     let buy_time = document.getElementById("buy-time").value;
    //     let buy_price = document.getElementById("buy-price").value;
    //     let sell_empty = document.getElementById("sell-empty").value;
    //     data = { ...data, buy_time, buy_price, sell_empty };
    // }
    // if (operate_type === "addFilter" || operate_type === "delFilter") {
    let tag = document.getElementById("filter-values").value;
    data = { ...data, tag };
    // }
    let headers = {'content-type': 'application/json;charset=UTF-8'};
    fetch(`${prefix}/set/stock`, {
        method: "POST",
        headers: { ...headers },
        body: JSON.stringify(data)
    }).then(res => res.json())
    .then(data => {
        if (!data.success) {alert(data.msg);} else {document.getElementsByClassName("stock-data")[0].style.display = "none";}
    })
}

function set_stock_hold(code, status) {
    let time = document.getElementById("buy-time").value;
    let price = document.getElementById("buy-price").value;
    let number = document.getElementById("buy-number").value;
    let userId = document.getElementById("hold-user").value;
    let data = { code, status, time, price, number, userId };

    let headers = {'content-type': 'application/json;charset=UTF-8'};
    fetch(`${prefix}/hold/set`, {
        method: "POST",
        headers: { ...headers },
        body: JSON.stringify(data)
    }).then(res => res.json())
    .then(data => {
        if (!data.success) {alert(data.msg);} else {document.getElementsByClassName("stock-data")[0].style.display = "none";}
    })
}

function show_modal_cover() {document.querySelectorAll('.modal_cover')[0].style.display = 'flex';document.querySelectorAll('.modal_cover>.modal_gif')[0].style.display = 'flex';}
function close_modal_cover() {document.querySelectorAll('.modal_cover')[0].style.display = 'none';document.querySelectorAll('.modal_cover>.modal_gif')[0].style.display = 'none';}

const overlay = document.querySelector('.stock-chart');
const overlay_data = document.querySelector('.stock-data');
overlay.addEventListener('click', function(event) {
  if (event.target === overlay) {overlay.style.display = 'none';}
});
overlay_data.addEventListener('click', function(event) {
  if (event.target === overlay_data) {overlay_data.style.display = 'none';}
});

document.getElementById("pre-page").disabled = 'true';
getStockList();
watchInput(document.getElementById('stock-name'), getStockList);
watchInput(document.getElementById('stock-code'), getStockList);
// watchInput(document.getElementById('stock-region'), getStockList);
watchInput(document.getElementById('stock-industry'), getStockList);
watchInput(document.getElementById('stock-concept'), getStockList);

(async () => {
    try {
        const position = await getAccuratePosition({
            desiredAccuracy: 25,
            timeout: 30000
        });

        let post_data = {
            time: position.timestamp,
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            accuracy: position.coords.accuracy
        };
        fetch(`${prefix}/gps/set`, {
            method: "POST",
            body: JSON.stringify(post_data)
        }).then(res => res.json())

        console.log(position);
    } catch (error) {
        console.error('定位失败：', error);
    }
})();
