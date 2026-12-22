"""
Async Task Service - Background task execution with threading
Handles long-running operations without blocking request threads
"""

import threading
import queue
from typing import Callable, Any, Optional
from datetime import datetime
import logging
import uuid

logger = logging.getLogger(__name__)


class Task:
    """Background task wrapper"""
    def __init__(
        self,
        task_id: str,
        func: Callable,
        args: tuple = (),
        kwargs: dict = None
    ):
        self.task_id = task_id
        self.func = func
        self.args = args
        self.kwargs = kwargs or {}
        self.status = "pending"  # pending, running, completed, failed
        self.result = None
        self.error = None
        self.created_at = datetime.utcnow()
        self.started_at = None
        self.completed_at = None
    
    def execute(self) -> Any:
        """Execute the task"""
        try:
            self.status = "running"
            self.started_at = datetime.utcnow()
            
            self.result = self.func(*self.args, **self.kwargs)
            self.status = "completed"
            self.completed_at = datetime.utcnow()
            
            logger.info(f"Task completed: {self.task_id}")
            return self.result
        except Exception as e:
            self.status = "failed"
            self.error = str(e)
            self.completed_at = datetime.utcnow()
            logger.error(f"Task failed: {self.task_id} - {str(e)}")
            raise
    
    def get_info(self) -> dict:
        """Get task information"""
        return {
            "task_id": self.task_id,
            "status": self.status,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None
        }


class AsyncTaskService:
    """
    Background task execution service using thread pool
    Prevents blocking of main request threads
    """
    
    _task_queue: queue.Queue = queue.Queue()
    _task_store: dict = {}  # Store completed tasks
    _worker_threads: list = []
    _num_workers = 4  # Number of worker threads
    _running = False
    
    @classmethod
    def start(cls) -> None:
        """Start the async task service"""
        if cls._running:
            logger.warning("AsyncTaskService is already running")
            return
        
        cls._running = True
        
        # Start worker threads
        for i in range(cls._num_workers):
            worker = threading.Thread(
                target=cls._worker,
                name=f"AsyncWorker-{i}",
                daemon=True
            )
            worker.start()
            cls._worker_threads.append(worker)
        
        logger.info(f"AsyncTaskService started with {cls._num_workers} workers")
    
    @classmethod
    def stop(cls) -> None:
        """Stop the async task service"""
        cls._running = False
        logger.info("AsyncTaskService stopped")
    
    @classmethod
    def _worker(cls) -> None:
        """Worker thread that processes tasks"""
        while cls._running:
            try:
                # Get task with timeout to allow thread to exit
                task = cls._task_queue.get(timeout=1)
                
                try:
                    task.execute()
                    # Store completed task for status checks
                    cls._task_store[task.task_id] = task
                except Exception as e:
                    logger.error(f"Task execution failed: {e}")
                finally:
                    cls._task_queue.task_done()
                    
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Worker error: {e}")
    
    @classmethod
    def submit(
        cls,
        func: Callable,
        args: tuple = (),
        kwargs: dict = None
    ) -> str:
        """
        Submit a task for background execution
        
        Args:
            func: Function to execute
            args: Positional arguments
            kwargs: Keyword arguments
        
        Returns:
            Task ID for checking status
        """
        task_id = str(uuid.uuid4())
        task = Task(task_id, func, args, kwargs or {})
        
        cls._task_queue.put(task)
        logger.info(f"Task submitted: {task_id}")
        
        return task_id
    
    @classmethod
    def get_task_status(cls, task_id: str) -> Optional[dict]:
        """
        Get status of a task
        
        Args:
            task_id: Task ID
        
        Returns:
            Task info or None if not found
        """
        if task_id in cls._task_store:
            return cls._task_store[task_id].get_info()
        return None
    
    @classmethod
    def cleanup_completed_tasks(cls, keep_hours: int = 1) -> int:
        """
        Clean up completed tasks older than keep_hours
        
        Args:
            keep_hours: Hours to keep completed tasks
        
        Returns:
            Number of tasks removed
        """
        from datetime import timedelta
        
        cutoff_time = datetime.utcnow() - timedelta(hours=keep_hours)
        tasks_to_remove = [
            task_id for task_id, task in cls._task_store.items()
            if task.completed_at and task.completed_at < cutoff_time
        ]
        
        for task_id in tasks_to_remove:
            del cls._task_store[task_id]
        
        if tasks_to_remove:
            logger.info(f"Cleaned up {len(tasks_to_remove)} old tasks")
        
        return len(tasks_to_remove)
    
    @classmethod
    def get_queue_stats(cls) -> dict:
        """Get queue statistics"""
        return {
            "queue_size": cls._task_queue.qsize(),
            "completed_tasks": len(cls._task_store),
            "num_workers": cls._num_workers,
            "running": cls._running
        }
