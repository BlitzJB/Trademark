import React, { useState, useEffect } from 'react';
import { Plus, Edit, Trash2, Download, FileSpreadsheet, Search, Database, Maximize2, X, ChevronLeft, ChevronRight, ChevronDown, ChevronUp } from 'lucide-react';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from './ui/table';
import { Checkbox } from './ui/checkbox';
import { getClientData, getClientDeviceMarks, getClientWordMarks } from '../services/api';

interface ClientRecord {
  id: string;
  sNo: number;
  applicationNumber: string;
  doaOrDou: string;
  proprietorName: string;
  companyName: string;
  class: string;
  deviceMark: string;
  // REMOVED: address field
  goodsAndServices: string;
  wordMark: string;
  legalStatus: string;
  entityType: string;
  validUpto: string;
}

interface ImageZoomModalProps {
  isOpen: boolean;
  onClose: () => void;
  imageUrl: string;
  title: string;
}

interface ClientDatabaseViewProps {
  onExportToReports?: (exportData: any) => void;
}

// Component for expandable goods and services
interface ExpandableTextProps {
  text: string;
  maxLines?: number;
}

const ExpandableText: React.FC<ExpandableTextProps> = ({ text, maxLines = 2 }) => {
  const [isExpanded, setIsExpanded] = useState(false);
  
  if (!text || text.length === 0) {
    return <span className="text-gray-400">N/A</span>;
  }

  // Estimate if text needs truncation (roughly 50 chars per line)
  const estimatedLines = Math.ceil(text.length / 50);
  const needsTruncation = estimatedLines > maxLines;
  
  // Create preview text (first ~100 characters for 2 lines)
  const previewLength = maxLines * 50;
  const previewText = needsTruncation ? text.substring(0, previewLength) + '...' : text;

  return (
    <div className="max-w-xs">
      <div className={`text-black dark:text-white text-sm ${!isExpanded ? 'line-clamp-2' : ''}`}>
        {isExpanded ? text : previewText}
      </div>
      {needsTruncation && (
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="flex items-center space-x-1 text-xs text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 mt-1 transition-colors"
        >
          {isExpanded ? (
            <>
              <ChevronUp className="w-3 h-3" />
              <span>Show less</span>
            </>
          ) : (
            <>
              <ChevronDown className="w-3 h-3" />
              <span>Show more</span>
            </>
          )}
        </button>
      )}
    </div>
  );
};

const ImageZoomModal: React.FC<ImageZoomModalProps> = ({ isOpen, onClose, imageUrl, title }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md" onClick={onClose}>
      <div className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 rounded-2xl max-w-4xl max-h-[90vh] flex flex-col shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-6 border-b border-gray-200 dark:border-gray-800">
          <h3 className="text-lg font-poppins font-semibold text-black dark:text-white">{title}</h3>
          <Button variant="outline" size="icon" onClick={onClose}>
            <X className="w-4 h-4" />
          </Button>
        </div>
        <div className="p-6 flex items-center justify-center">
          <img src={imageUrl} alt={title} className="max-w-full max-h-[60vh] object-contain" />
        </div>
      </div>
    </div>
  );
};

const ClientDatabaseView: React.FC<ClientDatabaseViewProps> = ({ onExportToReports }) => {
  const [clients, setClients] = useState<ClientRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedClients, setSelectedClients] = useState<string[]>([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [isAddingClient, setIsAddingClient] = useState(false);
  const [editingClient, setEditingClient] = useState<ClientRecord | null>(null);
  const [newClient, setNewClient] = useState<Partial<ClientRecord>>({});
  const [zoomModal, setZoomModal] = useState<{ isOpen: boolean; imageUrl: string; title: string }>({
    isOpen: false,
    imageUrl: '',
    title: ''
  });

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalRecords, setTotalRecords] = useState(0);
  const [loadingPage, setLoadingPage] = useState(false);
  const entriesPerPage = 200;

  // Load client data from backend API with pagination
  useEffect(() => {
    const loadClientData = async () => {
      try {
        setLoadingPage(true);
        console.log(`Loading client data - page ${currentPage}, ${entriesPerPage} per page`);
        
        // Get device marks and word marks with pagination
        const [deviceResponse, wordResponse] = await Promise.all([
          getClientDeviceMarks(currentPage, entriesPerPage),
          getClientWordMarks(currentPage, entriesPerPage)
        ]);
        
        const deviceMarks = deviceResponse.device_marks || [];
        const wordMarks = wordResponse.word_marks || [];
        
        console.log(`📊 Loaded ${deviceMarks.length} device marks and ${wordMarks.length} word marks for page ${currentPage}`);
        
        const formattedClients: ClientRecord[] = [];
        let serialNumber = (currentPage - 1) * entriesPerPage + 1;
        
        // Add device marks
        deviceMarks.forEach((device: any, index: number) => {
          formattedClients.push({
            id: `device-${currentPage}-${index}`,
            sNo: serialNumber++,
            applicationNumber: device.API_appno || `DEV-${index}`,
            doaOrDou: device.API_dateOfApp || 'N/A',
            proprietorName: device.API_propName || 'Unknown',
            companyName: device.API_buisnessName || '',
            class: device.API_class || 'N/A',
            deviceMark: device.API_imagepath || '/placeholder.svg',
            // REMOVED: address field mapping
            goodsAndServices: device.API_goodsAndserice || '',
            wordMark: device.API_tmAppliedFor || '',
            legalStatus: device.API_status || 'Active',
            entityType: 'Individual',
            validUpto: device.API_validUpto || 'N/A'
          });
        });

        // Add word marks
        wordMarks.forEach((word: any, index: number) => {
          formattedClients.push({
            id: `word-${currentPage}-${index}`,
            sNo: serialNumber++,
            applicationNumber: word.API_appno || `WRD-${index}`,
            doaOrDou: word.API_dateOfApp || 'N/A',
            proprietorName: word.API_propName || 'Unknown',
            companyName: word.API_buisnessName || '',
            class: word.API_class || 'N/A',
            deviceMark: '/placeholder.svg',
            // REMOVED: address field mapping
            goodsAndServices: word.API_goodsAndserice || '',
            wordMark: word.API_tmAppliedFor || '',
            legalStatus: word.API_status || 'Active',
            entityType: 'Individual',
            validUpto: word.API_validUpto || 'N/A'
          });
        });

        setClients(formattedClients);
        
        // Calculate pagination info from both responses
        const deviceTotal = deviceResponse.pagination?.total || 0;
        const wordTotal = wordResponse.pagination?.total || 0;
        const combinedTotal = deviceTotal + wordTotal;
        const combinedPages = Math.ceil(combinedTotal / entriesPerPage);
        
        setTotalRecords(combinedTotal);
        setTotalPages(combinedPages);
        
        console.log(`✅ Loaded page ${currentPage} of ${combinedPages} (${formattedClients.length} records, ${combinedTotal} total)`);
      } catch (error) {
        console.error('Failed to load client data:', error);
        setClients([]);
      } finally {
        setLoading(false);
        setLoadingPage(false);
      }
    };

    loadClientData();
  }, [currentPage]);

  // Filter clients based on search term
  const filteredClients = clients.filter(client =>
    client.applicationNumber.toLowerCase().includes(searchTerm.toLowerCase()) ||
    client.proprietorName.toLowerCase().includes(searchTerm.toLowerCase()) ||
    client.companyName.toLowerCase().includes(searchTerm.toLowerCase()) ||
    client.wordMark.toLowerCase().includes(searchTerm.toLowerCase()) ||
    client.goodsAndServices.toLowerCase().includes(searchTerm.toLowerCase())
  );

  // Pagination handlers
  const handlePageChange = (newPage: number) => {
    if (newPage >= 1 && newPage <= totalPages && newPage !== currentPage) {
      setCurrentPage(newPage);
      setSelectedClients([]); // Clear selections when changing pages
    }
  };

  const handleSelectAll = () => {
    if (selectedClients.length === filteredClients.length) {
      setSelectedClients([]);
    } else {
      setSelectedClients(filteredClients.map(client => client.id));
    }
  };

  const handleSelectClient = (clientId: string) => {
    setSelectedClients(prev =>
      prev.includes(clientId)
        ? prev.filter(id => id !== clientId)
        : [...prev, clientId]
    );
  };

  const handleAddClient = () => {
    if (newClient.proprietorName && newClient.applicationNumber) {
      const client: ClientRecord = {
        id: Date.now().toString(),
        sNo: clients.length + 1,
        applicationNumber: newClient.applicationNumber || '',
        doaOrDou: newClient.doaOrDou || '',
        proprietorName: newClient.proprietorName || '',
        companyName: newClient.companyName || '',
        class: newClient.class || '',
        deviceMark: newClient.deviceMark || '/placeholder.svg',
        // REMOVED: address field
        goodsAndServices: newClient.goodsAndServices || '',
        wordMark: newClient.wordMark || '',
        legalStatus: newClient.legalStatus || 'Active',
        entityType: newClient.entityType || 'Individual',
        validUpto: newClient.validUpto || 'N/A'
      };
      setClients(prev => [...prev, client]);
      setNewClient({});
      setIsAddingClient(false);
    }
  };

  const handleEditClient = (client: ClientRecord) => {
    setEditingClient(client);
    setNewClient(client);
  };

  const handleUpdateClient = () => {
    if (editingClient && newClient.proprietorName && newClient.applicationNumber) {
      setClients(prev =>
        prev.map(client =>
          client.id === editingClient.id
            ? { ...client, ...newClient }
            : client
        )
      );
      setEditingClient(null);
      setNewClient({});
    }
  };

  const handleDeleteClient = (clientId: string) => {
    setClients(prev => prev.filter(client => client.id !== clientId));
    setSelectedClients(prev => prev.filter(id => id !== clientId));
  };

  const handleExportToExcel = () => {
    const exportData = selectedClients.length > 0
      ? clients.filter(client => selectedClients.includes(client.id))
      : clients;

    // UPDATED: Removed Address column from CSV export
    const csvContent = [
      'S.No,Application Number,DOA/DOU,Proprietor Name,Company Name,Class,Goods and Services,Word Mark,Legal Status,Entity Type,Valid Upto',
      ...exportData.map(client => [
        client.sNo,
        `"${client.applicationNumber}"`,
        `"${client.doaOrDou}"`,
        `"${client.proprietorName}"`,
        `"${client.companyName}"`,
        `"${client.class}"`,
        `"${client.goodsAndServices}"`,
        `"${client.wordMark}"`,
        `"${client.legalStatus}"`,
        `"${client.entityType}"`,
        `"${client.validUpto}"`
      ].join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `client_database_page_${currentPage}_${new Date().toISOString().split('T')[0]}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    // Add to reports if callback provided
    if (onExportToReports) {
      const reportData = {
        title: `Client Database Export - Page ${currentPage} - ${new Date().toLocaleDateString()}`,
        type: 'client-database-export',
        format: 'excel',
        exportDate: new Date().toISOString(),
        data: exportData.map(client => ({
          ...client,
          exportType: 'Client Database'
        }))
      };
      onExportToReports(reportData);
    }
  };

  const handleImageClick = (imageUrl: string, title: string) => {
    setZoomModal({ isOpen: true, imageUrl, title });
  };

  if (loading) {
    return (
      <div className="p-6 space-y-6 bg-white dark:bg-black">
        <div className="flex items-center justify-center py-16">
          <div className="text-center">
            <div className="w-16 h-16 bg-gray-200 dark:bg-gray-800 rounded-full flex items-center justify-center mx-auto mb-4 animate-pulse">
              <Database className="w-8 h-8 text-gray-500 dark:text-gray-400" />
            </div>
            <h3 className="text-xl font-poppins font-semibold text-gray-600 dark:text-gray-400 mb-2">
              Loading Client Database
            </h3>
            <p className="font-poppins text-gray-500 dark:text-gray-400">
              Fetching all data from backend database...
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6 bg-white dark:bg-black">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-poppins font-bold text-black dark:text-white mb-2">Client Database</h2>
          <p className="font-poppins text-gray-600 dark:text-gray-400">
            {totalRecords.toLocaleString()} total records • Page {currentPage} of {totalPages} • Showing {filteredClients.length} records
          </p>
        </div>
        
        <div className="flex items-center space-x-3">
          <Button
            onClick={handleExportToExcel}
            variant="outline"
            className="flex items-center space-x-2 border-gray-300 dark:border-gray-700 text-black dark:text-white hover:bg-gray-100 dark:hover:bg-gray-900"
            disabled={clients.length === 0}
          >
            <FileSpreadsheet className="w-4 h-4" />
            <span>Export Page to Excel</span>
          </Button>
          <Button
            onClick={() => setIsAddingClient(true)}
            className="bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 flex items-center space-x-2"
          >
            <Plus className="w-4 h-4" />
            <span>Add Client</span>
          </Button>
        </div>
      </div>

      {/* Search and Pagination Controls */}
      <div className="flex items-center justify-between">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-500 dark:text-gray-400" />
          <Input
            placeholder="Search current page..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="pl-10"
          />
        </div>
        
        {/* Pagination Controls */}
        <div className="flex items-center space-x-4">
          {selectedClients.length > 0 && (
            <span className="text-sm font-poppins text-gray-600 dark:text-gray-400">
              {selectedClients.length} selected
            </span>
          )}
          
          <div className="flex items-center space-x-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => handlePageChange(currentPage - 1)}
              disabled={currentPage <= 1 || loadingPage}
              className="flex items-center space-x-1"
            >
              <ChevronLeft className="w-4 h-4" />
              <span>Previous</span>
            </Button>
            
            <span className="text-sm font-poppins text-gray-600 dark:text-gray-400 px-3">
              Page {currentPage} of {totalPages}
            </span>
            
            <Button
              variant="outline"
              size="sm"
              onClick={() => handlePageChange(currentPage + 1)}
              disabled={currentPage >= totalPages || loadingPage}
              className="flex items-center space-x-1"
            >
              <span>Next</span>
              <ChevronRight className="w-4 h-4" />
            </Button>
          </div>
        </div>
      </div>

      {/* Loading indicator for page changes */}
      {loadingPage && (
        <div className="text-center py-4">
          <div className="inline-flex items-center space-x-2 text-gray-600 dark:text-gray-400">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-600"></div>
            <span className="text-sm font-poppins">Loading page {currentPage}...</span>
          </div>
        </div>
      )}

      {/* Add/Edit Form - REMOVED Address field */}
      {(isAddingClient || editingClient) && (
        <div className="bg-gray-50 dark:bg-gray-900 border border-gray-300 dark:border-gray-700 rounded-xl p-6">
          <h3 className="text-lg font-poppins font-semibold text-black dark:text-white mb-4">
            {editingClient ? 'Edit Client' : 'Add New Client'}
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <Input
              placeholder="Application Number *"
              value={newClient.applicationNumber || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, applicationNumber: e.target.value }))}
            />
            <Input
              placeholder="DOA/DOU"
              value={newClient.doaOrDou || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, doaOrDou: e.target.value }))}
            />
            <Input
              placeholder="Proprietor Name *"
              value={newClient.proprietorName || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, proprietorName: e.target.value }))}
            />
            <Input
              placeholder="Company Name"
              value={newClient.companyName || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, companyName: e.target.value }))}
            />
            <Input
              placeholder="Class"
              value={newClient.class || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, class: e.target.value }))}
            />
            {/* REMOVED: Address input field */}
            <Input
              placeholder="Goods and Services"
              value={newClient.goodsAndServices || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, goodsAndServices: e.target.value }))}
            />
            <Input
              placeholder="Word Mark"
              value={newClient.wordMark || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, wordMark: e.target.value }))}
            />
            <Input
              placeholder="Legal Status"
              value={newClient.legalStatus || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, legalStatus: e.target.value }))}
            />
            <select
              value={newClient.entityType || 'Individual'}
              onChange={(e) => setNewClient(prev => ({ ...prev, entityType: e.target.value }))}
              className="h-10 border border-gray-300 dark:border-gray-700 bg-white dark:bg-black text-black dark:text-white rounded-md px-3 py-2 text-sm font-poppins focus:outline-none focus:ring-2 focus:ring-black dark:focus:ring-white focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-black"
            >
              <option value="Individual">Individual</option>
              <option value="Company">Company</option>
              <option value="Corporation">Corporation</option>
            </select>
            <Input
              placeholder="Valid Upto"
              value={newClient.validUpto || ''}
              onChange={(e) => setNewClient(prev => ({ ...prev, validUpto: e.target.value }))}
            />
          </div>
          <div className="flex items-center space-x-3 mt-6">
            <Button
              onClick={editingClient ? handleUpdateClient : handleAddClient}
              className="bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200"
            >
              {editingClient ? 'Update' : 'Add'} Client
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setIsAddingClient(false);
                setEditingClient(null);
                setNewClient({});
              }}
              className="border-gray-300 dark:border-gray-700 text-black dark:text-white hover:bg-gray-100 dark:hover:bg-gray-900"
            >
              Cancel
            </Button>
          </div>
        </div>
      )}

      {/* Table with current page data - REMOVED Address column */}
      {clients.length > 0 ? (
        <div className="bg-white dark:bg-black border border-gray-300 dark:border-gray-700 rounded-xl overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow className="bg-gray-50 dark:bg-gray-900 border-b border-gray-300 dark:border-gray-700">
                <TableHead className="w-12">
                  <Checkbox
                    checked={selectedClients.length === filteredClients.length && filteredClients.length > 0}
                    onCheckedChange={handleSelectAll}
                  />
                </TableHead>
                <TableHead className="text-black dark:text-white font-semibold">S.No</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Application Number</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">DOA/DOU</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Proprietor Name</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Company Name</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Class</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Device Mark</TableHead>
                {/* REMOVED: Address column header */}
                <TableHead className="text-black dark:text-white font-semibold">Goods and Services</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Word Mark</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Legal Status</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Entity Type</TableHead>
                <TableHead className="text-black dark:text-white font-semibold">Valid Upto</TableHead>
                <TableHead className="w-20 text-black dark:text-white font-semibold">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filteredClients.map((client) => (
                <TableRow key={client.id} className="hover:bg-gray-50 dark:hover:bg-gray-900/50 border-b border-gray-200 dark:border-gray-800">
                  <TableCell>
                    <Checkbox
                      checked={selectedClients.includes(client.id)}
                      onCheckedChange={() => handleSelectClient(client.id)}
                    />
                  </TableCell>
                  <TableCell className="font-medium text-black dark:text-white">{client.sNo}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.applicationNumber}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.doaOrDou}</TableCell>
                  <TableCell className="font-medium text-black dark:text-white">{client.proprietorName}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.companyName}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.class}</TableCell>
                  <TableCell>
                    <img 
                      src={client.deviceMark} 
                      alt="Device Mark" 
                      className="w-12 h-12 object-contain cursor-pointer hover:opacity-80 transition-opacity"
                      onClick={() => handleImageClick(client.deviceMark, `${client.proprietorName} - Device Mark`)}
                    />
                  </TableCell>
                  {/* REMOVED: Address table cell */}
                  <TableCell>
                    <ExpandableText text={client.goodsAndServices} />
                  </TableCell>
                  <TableCell className="font-medium text-black dark:text-white">{client.wordMark}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.legalStatus}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.entityType}</TableCell>
                  <TableCell className="text-black dark:text-white">{client.validUpto}</TableCell>
                  <TableCell>
                    <div className="flex items-center space-x-1">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleEditClient(client)}
                        className="h-8 w-8 p-0 border-gray-300 dark:border-gray-700"
                      >
                        <Edit className="w-3 h-3" />
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleDeleteClient(client.id)}
                        className="h-8 w-8 p-0 text-red-600 hover:text-red-700 border-gray-300 dark:border-gray-700"
                      >
                        <Trash2 className="w-3 h-3" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <div className="text-center py-16 bg-white dark:bg-black">
          <div className="w-16 h-16 bg-gray-200 dark:bg-gray-800 rounded-full flex items-center justify-center mx-auto mb-4">
            <Database className="w-8 h-8 text-gray-500 dark:text-gray-400" />
          </div>
          <h3 className="text-xl font-poppins font-semibold text-gray-600 dark:text-gray-400 mb-4">
            {searchTerm ? 'No matching clients found' : 'No client data available'}
          </h3>
          <p className="font-poppins text-gray-500 dark:text-gray-400 max-w-md mx-auto">
            {searchTerm ? 'Try adjusting your search terms.' : 'Client data will be loaded from your backend database.'}
          </p>
        </div>
      )}

      {/* Bottom Pagination */}
      <div className="flex items-center justify-between border-t border-gray-200 dark:border-gray-800 pt-4">
        <div className="text-sm font-poppins text-gray-600 dark:text-gray-400">
          Showing {((currentPage - 1) * entriesPerPage) + 1} to {Math.min(currentPage * entriesPerPage, totalRecords)} of {totalRecords.toLocaleString()} entries
        </div>
        
        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => handlePageChange(1)}
            disabled={currentPage <= 1 || loadingPage}
          >
            First
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => handlePageChange(currentPage - 1)}
            disabled={currentPage <= 1 || loadingPage}
          >
            Previous
          </Button>
          
          {/* Page numbers */}
          <div className="flex items-center space-x-1">
            {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
              let pageNum;
              if (totalPages <= 5) {
                pageNum = i + 1;
              } else if (currentPage <= 3) {
                pageNum = i + 1;
              } else if (currentPage >= totalPages - 2) {
                pageNum = totalPages - 4 + i;
              } else {
                pageNum = currentPage - 2 + i;
              }
              
              return (
                <Button
                  key={pageNum}
                  variant={currentPage === pageNum ? "default" : "outline"}
                  size="sm"
                  onClick={() => handlePageChange(pageNum)}
                  disabled={loadingPage}
                  className="w-8 h-8 p-0"
                >
                  {pageNum}
                </Button>
              );
            })}
          </div>
          
          <Button
            variant="outline"
            size="sm"
            onClick={() => handlePageChange(currentPage + 1)}
            disabled={currentPage >= totalPages || loadingPage}
          >
            Next
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => handlePageChange(totalPages)}
            disabled={currentPage >= totalPages || loadingPage}
          >
            Last
          </Button>
        </div>
      </div>

      <ImageZoomModal
        isOpen={zoomModal.isOpen}
        onClose={() => setZoomModal({ isOpen: false, imageUrl: '', title: '' })}
        imageUrl={zoomModal.imageUrl}
        title={zoomModal.title}
      />
    </div>
  );
};

export default ClientDatabaseView;