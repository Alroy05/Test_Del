'use client';

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";

interface Column {
  Header: string;
  accessor?: string;
  Cell?: (props: any) => any;
  /* Columns with an accessor are sortable unless this is false */
  canSort?: boolean;
  /* Any CSS width, e.g. "160px" or "10rem" (not a Tailwind class) */
  width?: string;
  /* Let long cell content wrap instead of staying on one line */
  wrap?: boolean;
}

interface TableContainerProps {
  columns: Column[];
  data: any[];
  total?: string | number;
  isGlobalSearch?: boolean;
  isGlobalFilter?: boolean;
  /* Sort applied on first render, e.g. { key: "created_date", direction: "desc" } */
  initialSort?: { key: string; direction: 'asc' | 'desc' } | null;
  /* Go back to page 1 whenever the data array changes (e.g. after a filter) */
  autoResetPage?: boolean;
  /* Stable key per row, so cells with their own state stay on the right row */
  getRowId?: (row: any, index: number) => string | number;
}

const TableContainer: React.FC<TableContainerProps> = ({
  columns,
  data,
  total,
  isGlobalSearch = false,
  isGlobalFilter = false,
  initialSort = null,
  autoResetPage = false,
  getRowId,
}) => {
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [searchTerm, setSearchTerm] = useState("");
  const [sortConfig, setSortConfig] = useState<{ key: string; direction: 'asc' | 'desc' } | null>(initialSort);

  useEffect(() => {
    if (autoResetPage) setCurrentPage(1);
  }, [data, autoResetPage]);

  const isSortable = (column: Column) => !!column.accessor && column.canSort !== false;

  // Filter data based on search term
  const filteredData = useMemo(() => {
    if (!searchTerm) return data;
    
    return data.filter((row) =>
      Object.values(row).some((value) =>
        String(value).toLowerCase().includes(searchTerm.toLowerCase())
      )
    );
  }, [data, searchTerm]);

  // Sort data
  const sortedData = useMemo(() => {
    if (!sortConfig) return filteredData;

    const sorted = [...filteredData].sort((a, b) => {
      const aValue = a[sortConfig.key] ?? "";
      const bValue = b[sortConfig.key] ?? "";

      if (aValue < bValue) {
        return sortConfig.direction === 'asc' ? -1 : 1;
      }
      if (aValue > bValue) {
        return sortConfig.direction === 'asc' ? 1 : -1;
      }
      return 0;
    });

    return sorted;
  }, [filteredData, sortConfig]);

  // Paginate data
  const paginatedData = useMemo(() => {
    const startIndex = (currentPage - 1) * pageSize;
    return sortedData.slice(startIndex, startIndex + pageSize);
  }, [sortedData, currentPage, pageSize]);

  const totalPages = Math.max(1, Math.ceil(sortedData.length / pageSize));

  // Keep the current page valid when the data shrinks
  useEffect(() => {
    if (currentPage > totalPages) setCurrentPage(totalPages);
  }, [currentPage, totalPages]);

  const handleSort = (columnKey: string) => {
    let direction: 'asc' | 'desc' = 'asc';
    if (sortConfig && sortConfig.key === columnKey && sortConfig.direction === 'asc') {
      direction = 'desc';
    }
    setSortConfig({ key: columnKey, direction });
  };

  const handlePageChange = (page: number) => {
    setCurrentPage(Math.max(1, Math.min(page, totalPages)));
  };

  const getSortIcon = (columnKey: string) => {
    if (!sortConfig || sortConfig.key !== columnKey) return null;
    return sortConfig.direction === 'asc' ? (
      <i className="ri-arrow-up-line ml-1 align-bottom"></i>
    ) : (
      <i className="ri-arrow-down-line ml-1 align-bottom"></i>
    );
  };

  return (
    <div>
      {/* Search and Filters */}
      {(isGlobalSearch || isGlobalFilter) && (
        <div className="flex flex-wrap items-center gap-4 mb-4">
          {isGlobalSearch && (
            <div className="w-full sm:w-auto">
              <select
                className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setCurrentPage(1);
                }}
              >
                {[10, 20, 30, 40, 50].map((size) => (
                  <option key={size} value={size}>
                    Show {size}
                  </option>
                ))}
              </select>
            </div>
          )}
          {isGlobalFilter && (
            <div className="w-full sm:w-1/3">
              <div className="relative">
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => {
                    setSearchTerm(e.target.value);
                    setCurrentPage(1);
                  }}
                  placeholder={`${data.length} records...`}
                  className="w-full px-4 py-2 pl-10 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
                <i className="bx bx-search-alt absolute left-3 top-3 text-gray-400"></i>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto" style={{ maxHeight: '500px' }}>
        <table className="w-full border-collapse border border-gray-300 dark:bg-neutral-900">
          <thead className="sticky top-0 bg-[#005EB8] text-white z-10">
            <tr className="bg-kpmg-blue dark:bg-neutral-800">
              {columns.map((column, idx) => (
                <th
                  key={idx}
                  className={`px-4 py-3 text-left font-semibold border border-gray-300 text-[13px] text-white tracking-wider ${isSortable(column) ? "cursor-pointer" : ""}`}
                  onClick={() => isSortable(column) && handleSort(column.accessor!)}
                  style={{ width: column.width, minWidth: column.width }}
                >
                  <div className="flex items-center">
                    {column.Header}
                    {isSortable(column) && getSortIcon(column.accessor!)}
                  </div>
                </th>
              ))}
            </tr>
          </thead>

          <tbody className="divide-y divide-neutral-300/80 dark:divide-neutral-800">
            {paginatedData.length > 0 ? (
              paginatedData.map((row, rowIdx) => (
                <tr key={getRowId ? getRowId(row, rowIdx) : rowIdx} className="hover:bg-gray-50 dark:hover:bg-neutral-800 border-b border-gray-200 ">
                  {columns.map((column, colIdx) => (
                    <td
                      key={colIdx}
                      style={{ width: column.width, minWidth: column.width }}
                      className={`px-4 py-3 border border-gray-300 text-[13px] text-neutral-900 dark:text-neutral-100 ${column.wrap ? "align-top whitespace-normal break-words" : "whitespace-nowrap"}`}
                    >
                      {column.Cell 
                        ? column.Cell({ row: { original: row } })
                        : column.accessor 
                        ? row[column.accessor] 
                        : ''}
                    </td>
                  ))}
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={columns.length} className="px-4 py-8 text-center text-gray-500">
                  No data found
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex flex-wrap items-center justify-center gap-4 mt-4 px-2 ">
        <div className="hidden md:block whitespace-nowrap text-[13px] text-neutral-900 dark:text-neutral-100 dark:bg-neutral-900">
          Total logs: <strong>{total || sortedData.length}</strong>
        </div>

        <div>
          <select
            className="px-3 py-2 border border-gray-300 rounded focus:ring-2 focus:ring-blue-500 focus:border-transparent whitespace-nowrap text-[13px] text-neutral-900 dark:text-neutral-100 dark:bg-neutral-900"
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setCurrentPage(1);
            }}
          >
            {[10, 25, 50].map((size) => (
              <option key={size} value={size}>
                Show {size}
              </option>
            ))}
          </select>
        </div>

        <button
          onClick={() => handlePageChange(currentPage - 1)}
          disabled={currentPage === 1}
          className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors whitespace-nowrap text-[13px] dark:text-neutral-100 dark:bg-neutral-900"
        >
          {"<"}
        </button>

        <div className="hidden md:block whitespace-nowrap text-[13px] text-neutral-900 dark:text-neutral-100 dark:bg-neutral-900">
          Page <strong>{currentPage} of {totalPages || 1}</strong>
        </div>

        <input
          type="number"
          min={1}
          max={totalPages}
          value={currentPage}
          onChange={(e) => handlePageChange(Number(e.target.value))}
          className="w-20 px-3 py-2 border border-gray-300 rounded focus:ring-2 focus:ring-blue-500 focus:border-transparent whitespace-nowrap text-[13px] text-neutral-900 dark:text-neutral-100 dark:bg-neutral-900"
        />

        <button
          onClick={() => handlePageChange(currentPage + 1)}
          disabled={currentPage === totalPages}
          className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors whitespace-nowrap text-[13px] dark:text-neutral-100 dark:bg-neutral-900"
        >
          {">"}
        </button>
      </div>
    </div>
  );
};

export default TableContainer;
