'use client'

import {
  Button,
  Group,
  Modal,
  NumberInput,
  Select as MantineSelect,
  Stack,
  TextInput,
} from '@mantine/core'
import { createFileRoute, Link, useSearch } from '@tanstack/react-router'
import { FileSpreadsheet, PackagePlus } from 'lucide-react'
import { useState } from 'react'
import { FormProvider } from 'react-hook-form'

import { Breadcrumbs } from '@/components/common/breadcrumbs'
import ContentSection from '@/components/common/content-section'
import FilterSection from '@/components/common/filter-section'
import { PageSectionHeader } from '@/components/common/page-section-header'
import Pagination from '@/components/common/pagination'
import Select from '@/components/common/select'
import TableSkeleton from '@/components/common/skeletons/table-skeleton'
import { Icons } from '@/components/icons'
import { Can } from '@/components/providers/ability'
import { ServerError } from '@/components/server-error'
import { SuppliersTable } from '@/components/suppliers/table'
import useSupplier from '@/hooks/supplier/useSupplier'
import { downloadSupplierEvaluationReport } from '@/services/api/supplierEvaluationReport'

export const Route = createFileRoute('/_dashboard/suppliers/')({
  validateSearch: (search: Record<string, unknown>): FormFilter => {
    return {
      name: (search.name as string) || '',
      cnpj: (search.cnpj as string) || '',
      status: (search.status as string) || '',
      risk: (search.risk as string) || '',
      page: Number(search.page) || 1,
    }
  },
  errorComponent: () => <ServerError />,
  pendingComponent: () => <TableSkeleton />,
  component: SuppliersPage,
})

interface FormFilter {
  name?: string
  cnpj?: string
  status?: string
  risk?: string
  page?: number
}

function SuppliersPage() {
  const searchParams = useSearch({ from: '/_dashboard/suppliers/' })
  const {
    page,
    data,
    isPending,
    error,
    onPageChange,
    pageSize,
    onPageSizeChange,
    filterOpened,
    toggleFilter,
    formFilter,
    onSearch,
    onClearFilters,
  } = useSupplier({ searchParams })

  const [isReportModalOpen, setIsReportModalOpen] = useState(false)
  const [reportYear, setReportYear] = useState<number>(new Date().getFullYear())
  const [reportPeriodNumber, setReportPeriodNumber] = useState<string | null>('')
  const [isDownloadingReport, setIsDownloadingReport] = useState(false)

  const handleDownloadReport = async () => {
    setIsDownloadingReport(true)
    try {
      await downloadSupplierEvaluationReport({
        evaluationYear: reportYear,
        periodType: 'QUADRIMESTER',
        periodNumber: reportPeriodNumber ? Number(reportPeriodNumber) : null,
      })
      setIsReportModalOpen(false)
    } finally {
      setIsDownloadingReport(false)
    }
  }

  if (isPending) return <TableSkeleton />
  if (error) return <ServerError />

  return (
    <>
      <Breadcrumbs />
      <PageSectionHeader
        title="Fornecedores"
        actions={
          <Group gap="sm">
            <Button
              variant="light"
              color="teal"
              radius="md"
              leftSection={<FileSpreadsheet size={18} />}
              onClick={() => setIsReportModalOpen(true)}
            >
              Relatório de Avaliações
            </Button>
            <Can I="add" a="supplier">
              <Button
                variant="filled"
                radius="md"
                component={Link}
                href="/suppliers/add"
              >
                <PackagePlus />
                &nbsp;Novo Fornecedor
              </Button>
            </Can>
          </Group>
        }
      />
      <Modal
        opened={isReportModalOpen}
        onClose={() => setIsReportModalOpen(false)}
        title="Relatório Consolidado de Avaliação de Fornecedores"
        centered
      >
        <Stack gap="md">
          <NumberInput
            label="Ano da Avaliação"
            placeholder="Ex: 2026"
            value={reportYear}
            onChange={(val) =>
              setReportYear(
                typeof val === 'number' ? val : new Date().getFullYear(),
              )
            }
            min={2020}
            max={2035}
          />
          <MantineSelect
            label="Quadrimestre"
            placeholder="Selecione o quadrimestre"
            value={reportPeriodNumber}
            onChange={setReportPeriodNumber}
            data={[
              { value: '', label: 'Todos os Quadrimestres' },
              { value: '1', label: '1º Quadrimestre (Q1)' },
              { value: '2', label: '2º Quadrimestre (Q2)' },
              { value: '3', label: '3º Quadrimestre (Q3)' },
            ]}
          />
          <Group justify="flex-end" mt="md">
            <Button
              variant="outline"
              onClick={() => setIsReportModalOpen(false)}
            >
              Cancelar
            </Button>
            <Button
              color="teal"
              leftSection={<FileSpreadsheet size={16} />}
              loading={isDownloadingReport}
              onClick={handleDownloadReport}
            >
              Baixar Planilha Excel
            </Button>
          </Group>
        </Stack>
      </Modal>
      <ContentSection
        footer={
          <Pagination
            value={page}
            onChange={onPageChange}
            total={data ? Math.ceil(data.count / Number(pageSize)) : 0}
            totalOfItems={data ? data.count : 0}
            pageSize={pageSize}
            onPageSizeChange={onPageSizeChange}
            disabled={isPending || (data ? data.count === 0 : true)}
          />
        }
      >
        <FormProvider {...formFilter}>
          <FilterSection
            open={filterOpened}
            onToggle={toggleFilter}
            onClear={onClearFilters}
            onSubmit={formFilter.handleSubmit(onSearch)}
            submitting={isPending}
            cols={4}
          >
            <TextInput
              label="Nome do fornecedor"
              {...formFilter.register('name')}
              miw={200}
              rightSection={<Icons.search size={20} />}
            />
            <TextInput label="CPF/CNPJ" {...formFilter.register('cnpj')} />
            <Select
              name="status"
              label="Status"
              data={[
                { value: '', label: 'Todos' },
                { value: 'ATIVO', label: 'Ativo' },
                { value: 'INATIVO', label: 'Inativo' },
                { value: 'BLOQUEADO', label: 'Bloqueado' },
                { value: 'PENDENTE', label: 'Pendente' },
              ]}
            />
            <Select
              name="risk"
              label="Grau de risco"
              data={[
                { value: '', label: 'Todos' },
                { value: '3', label: 'Alto' },
                { value: '2', label: 'Médio' },
                { value: '1', label: 'Baixo' },
              ]}
            />
          </FilterSection>
        </FormProvider>
        <SuppliersTable data={data} />
      </ContentSection>
    </>
  )
}
