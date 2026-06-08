"""
Docker 沙盒执行器
将 AI 生成的 Python 代码写入临时文件，在隔离容器中安全执行
隔离策略：断网 + 内存限制 + CPU 限制 + 非 root 用户 + 超时强杀
"""

import os
import time
import tempfile
import docker
from docker.errors import DockerException

from src.sandbox.models import ExecutionResult

# 沙盒使用的 Docker 镜像（由 Dockerfile.sandbox 构建）
SANDBOX_IMAGE = "react-agent-sandbox:latest"

# 若本地沙盒镜像不存在，回退使用官方镜像（功能完整但缺少 numpy 等额外包）
FALLBACK_IMAGE = "python:3.11-slim"


class SandboxExecutor:
    """
    Docker 隔离代码执行器
    每次 run() 调用都启动一个全新容器，执行完毕后自动销毁
    """

    def __init__(self, timeout: int = 10):
        """
        初始化执行器
        :param timeout: 代码执行超时秒数，超时后强杀容器
        """
        self.timeout = timeout
        # 初始化 Docker 客户端（使用本地 Docker Desktop / Docker daemon）
        try:
            self.client = docker.from_env()
            self.client.ping()  # 测试连通性
        except DockerException as e:
            raise RuntimeError(f"无法连接 Docker，请确保 Docker 已启动：{e}")

        # 确定使用哪个镜像
        self.image = self._resolve_image()

    def _resolve_image(self) -> str:
        """检查沙盒镜像是否存在，不存在则回退到官方镜像"""
        try:
            self.client.images.get(SANDBOX_IMAGE)
            return SANDBOX_IMAGE
        except docker.errors.ImageNotFound:
            print(f"[沙盒] 未找到 {SANDBOX_IMAGE}，使用回退镜像 {FALLBACK_IMAGE}")
            return FALLBACK_IMAGE

    def run(self, code: str) -> ExecutionResult:
        """
        在隔离 Docker 容器中执行 Python 代码
        :param code: 要执行的完整 Python 代码字符串
        :return: ExecutionResult 包含 stdout、stderr、退出码等信息
        """
        # 将代码写入宿主机临时文件，挂载到容器内
        tmp_file = None
        container = None
        start_time = time.time()

        try:
            # 创建临时 Python 文件
            with tempfile.NamedTemporaryFile(
                suffix=".py",
                delete=False,
                mode="w",
                encoding="utf-8",
                dir="/tmp"
            ) as f:
                f.write(code)
                tmp_file = f.name

            # 启动容器，采用多重隔离措施
            container = self.client.containers.run(
                image=self.image,
                command="python /solution.py",

                # ── 文件系统隔离 ──────────────────────────────
                # 将临时文件只读挂载到容器 /solution.py
                volumes={tmp_file: {"bind": "/solution.py", "mode": "ro"}},

                # ── 网络隔离 ──────────────────────────────────
                # 完全禁用网络，防止代码发起外部请求
                network_disabled=True,

                # ── 资源限制 ──────────────────────────────────
                mem_limit="256m",           # 内存上限 256MB
                memswap_limit="256m",       # 禁用 swap（swap = mem 则无额外 swap）
                nano_cpus=1_000_000_000,    # CPU 限制 1 核

                # ── 用户权限隔离 ──────────────────────────────
                # 以无特权用户身份运行，防止容器内权限提升
                user="65534",               # nobody 用户 UID

                # ── 安全选项 ──────────────────────────────────
                security_opt=["no-new-privileges"],

                # 执行完毕不自动删除容器（需要先读取日志再删除）
                remove=False,
                detach=True,    # 后台运行，手动等待超时
                stdout=True,
                stderr=True,
            )

            # 等待容器执行完毕，超时则强杀
            timed_out = False
            exit_code = 0
            try:
                result = container.wait(timeout=self.timeout)
                exit_code = result["StatusCode"]
            except Exception:
                # 超时，强制终止容器
                container.kill()
                timed_out = True
                exit_code = -1

            # 读取容器输出
            stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")

        finally:
            # 清理：删除容器和临时文件
            if container:
                try:
                    container.remove(force=True)
                except Exception:
                    pass
            if tmp_file and os.path.exists(tmp_file):
                os.unlink(tmp_file)

        elapsed_ms = int((time.time() - start_time) * 1000)

        return ExecutionResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            timed_out=timed_out,
            execution_ms=elapsed_ms,
        )
