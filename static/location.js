function getAccuratePosition(options = {}) {
  const {
    desiredAccuracy = 25,
    timeout = 30000,
    maximumAge = 0,
    enableHighAccuracy = true
  } = options;

  return new Promise((resolve, reject) => {
    if (!('geolocation' in navigator)) {
      reject(new Error('当前浏览器不支持定位'));
      return;
    }

    if (!window.isSecureContext) {
      reject(new Error('定位需要在 HTTPS 或 localhost 环境下使用'));
      return;
    }

    let watchId = null;
    let bestPosition = null;
    let finished = false;

    function cleanup() {
      finished = true;
      clearTimeout(timer);

      if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId);
      }
    }

    const timer = setTimeout(() => {
      if (finished) return;

      cleanup();

      if (bestPosition) {
        resolve(bestPosition);
      } else {
        reject(new Error('定位超时'));
      }
    }, timeout);

    watchId = navigator.geolocation.watchPosition(
      position => {
        if (finished) return;

        const accuracy = Number(position.coords.accuracy);

        const bestAccuracy = bestPosition
          ? Number(bestPosition.coords.accuracy)
          : Infinity;

        if (
          !bestPosition ||
          (Number.isFinite(accuracy) && accuracy <= bestAccuracy)
        ) {
          bestPosition = position;
        }

        if (Number.isFinite(accuracy) && accuracy <= desiredAccuracy) {
          cleanup();
          resolve(position);
        }
      },
      error => {
        if (finished) return;

        cleanup();

        if (
          bestPosition &&
          (error.code === error.TIMEOUT ||
            error.code === error.POSITION_UNAVAILABLE)
        ) {
          resolve(bestPosition);
          return;
        }

        if (error.code === error.PERMISSION_DENIED) {
          reject(new Error('定位权限被拒绝，请允许当前网站访问位置并开启精确位置'));
        } else if (error.code === error.POSITION_UNAVAILABLE) {
          reject(new Error('当前位置不可用，请检查系统定位服务或稍后重试'));
        } else if (error.code === error.TIMEOUT) {
          reject(new Error('定位超时，请检查 GPS 信号或稍后重试'));
        } else {
          reject(new Error('定位失败'));
        }
      },
      {
        enableHighAccuracy,
        maximumAge,
        timeout: timeout + 1000
      }
    );
  });
}